
from __future__ import annotations

import re
import smtplib
import ssl
from datetime import datetime, timezone
from email.message import EmailMessage

from models.user import User
from models.recipe import Recipe
from models.recipe_rating import RecipeRating
from models.personal_note import PersonalNote
from repositories.user_recipe_repository import UserRecipeRepository


class UserRecipeService:
    """Manages a user's saved, completed, rated, and noted recipes.

    An action returns False when an SRS precondition is not met (for example,
    the recipe is already saved), and raises ValueError when the input itself
    is invalid. UserRecipeController turns these into HTTP responses.
    """

    MIN_STARS = 1
    MAX_STARS = 5
    MAX_NOTE_LENGTH = 2000  # matches maxlength on the recipe page's note box

    _EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    def __init__(
        self,
        user_recipe_repository: UserRecipeRepository,
        smtp_host: str = "",
        smtp_port: int = 587,
        smtp_from: str = "",
        smtp_username: str = "",
        smtp_password: str = "",
        smtp_starttls: bool = True
    ) -> None:
        """The smtp_* settings (from backend/.env) are only needed for Share
        Recipe. Without a host and a from address, sharing is not available."""
        self._user_recipe_repository = user_recipe_repository
        self._smtp_host = smtp_host
        self._smtp_port = smtp_port
        self._smtp_from = smtp_from
        self._smtp_username = smtp_username
        self._smtp_password = smtp_password
        self._smtp_starttls = smtp_starttls

    # 3.1.4 Save Recipes
    def save_recipe(self, user: User, recipe: Recipe) -> bool:
        """False if the recipe is already saved, so no duplicate is added."""
        if self.is_saved(user, recipe):
            return False
        self._user_recipe_repository.add_saved(
            user.user_id, recipe.recipe_id
        )
        return True

    # 3.1.26 Remove Saved Recipe
    def remove_saved_recipe(
        self, user: User, recipe: Recipe
    ) -> bool:
        """False if the recipe is not in the user's saved recipes."""
        if not self.is_saved(user, recipe):
            return False
        self._user_recipe_repository.remove_saved(
            user.user_id, recipe.recipe_id
        )
        return True

    # 3.1.20 Rate Recipe
    def rate_recipe(
        self, user: User, recipe: Recipe, stars: int
    ) -> bool:
        """Saves or replaces the user's rating. The SRS says users rate a
        saved recipe, so this returns False if the recipe is not saved."""
        # bool is a subclass of int in Python, so True/False are rejected too.
        if type(stars) is not int or not self.MIN_STARS <= stars <= self.MAX_STARS:
            raise ValueError(
                f"Rating must be a whole number from {self.MIN_STARS} to {self.MAX_STARS}."
            )
        if not self.is_saved(user, recipe):
            return False

        rating = RecipeRating(
            user=user,
            recipe=recipe,
            stars=stars
        )

        self._user_recipe_repository.save_rating(rating)
        return True

    # 3.1.29 Add Personal Notes
    def add_note(
        self, user: User, recipe: Recipe, note_text: str
    ) -> bool:
        """Saves or replaces the user's private note on the recipe."""
        if not isinstance(note_text, str) or not note_text.strip():
            raise ValueError("Write a note before saving.")
        note_text = note_text.strip()
        if len(note_text) > self.MAX_NOTE_LENGTH:
            raise ValueError(f"Notes can be at most {self.MAX_NOTE_LENGTH} characters.")

        note = PersonalNote(
            user=user,
            recipe=recipe,
            note_text=note_text,
            updated_at=datetime.now(timezone.utc)
        )

        self._user_recipe_repository.save_note(note)
        return True

    # 3.1.30 Mark Recipe as Completed (follows the sequence diagram)
    def mark_completed(
        self, user: User, recipe: Recipe
    ) -> bool:
        """False if the recipe is already completed."""
        if self.is_completed(user, recipe):
            return False
        self._user_recipe_repository.add_completed(
            user.user_id, recipe.recipe_id
        )
        return True

    # 3.1.17 Share Recipe
    def share_recipe(
        self, recipe: Recipe, email: str
    ) -> bool:
        """Emails the recipe's details to the given address. Raises
        NotImplementedError when this server has no mail settings, ValueError
        for an invalid address, and ConnectionError if the mail server cannot
        be reached or refuses the message."""
        if not self._smtp_host or not self._smtp_from:
            raise NotImplementedError("Sharing by email is not set up on this server.")
        if not isinstance(email, str) or len(email.strip()) > 254 or not self._EMAIL_PATTERN.match(email.strip()):
            raise ValueError("Enter a valid email address to share with.")
        subject = "Recipe: " + " ".join((recipe.title or "Untitled recipe").split())  # no line breaks in a header
        self._send_email(email.strip(), subject, self._recipe_text(recipe))
        return True

    def get_saved_recipes(self, user: User) -> list[Recipe]:
        return self._user_recipe_repository.find_saved(
            user.user_id
        )

    def get_completed_recipes(self, user: User) -> list[Recipe]:
        return self._user_recipe_repository.find_completed(
            user.user_id
        )

    def get_rating(
        self, user: User, recipe: Recipe
    ) -> RecipeRating | None:
        return self._user_recipe_repository.find_rating(user, recipe)

    def get_note(
        self, user: User, recipe: Recipe
    ) -> PersonalNote | None:
        return self._user_recipe_repository.find_note(user, recipe)

    def is_saved(self, user: User, recipe: Recipe) -> bool:
        return self._contains(self.get_saved_recipes(user), recipe)

    def is_completed(self, user: User, recipe: Recipe) -> bool:
        return self._contains(self.get_completed_recipes(user), recipe)

    def _send_email(self, to_address: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self._smtp_from
        message["To"] = to_address
        message["Subject"] = subject
        message.set_content(body)
        try:
            with smtplib.SMTP(self._smtp_host, self._smtp_port, timeout=15) as smtp:
                if self._smtp_starttls:
                    smtp.starttls(context=ssl.create_default_context())
                if self._smtp_username:
                    smtp.login(self._smtp_username, self._smtp_password)
                smtp.send_message(message)
        except (smtplib.SMTPException, OSError) as error:
            raise ConnectionError("Could not send the email.") from error

    @staticmethod
    def _recipe_text(recipe: Recipe) -> str:
        """The recipe as plain text for the share email."""
        lines = [recipe.title, ""]
        if recipe.description:
            lines += [recipe.description, ""]
        lines.append(f"Servings: {recipe.servings}")
        lines += ["", "Ingredients:"]
        for item in recipe.ingredients:
            amount = f"{item.quantity:g}" if item.quantity else ""
            lines.append("- " + " ".join(part for part in (amount, item.unit, item.name) if part))
        lines += ["", "Steps:"]
        for step in sorted(recipe.steps, key=lambda s: s.step_number):
            lines.append(f"{step.step_number}. {step.instruction_text}")
        lines += ["", "Shared from Portable Pantry. Always check ingredients for allergens."]
        return "\n".join(lines)

    @staticmethod
    def _contains(recipes: list[Recipe], recipe: Recipe) -> bool:
        return any(item.recipe_id == recipe.recipe_id for item in recipes)
