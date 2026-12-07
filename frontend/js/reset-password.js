"use strict";

class PasswordResetPage {
  #api = new ApiClient();
  #token = new URLSearchParams(window.location.hash.slice(1)).get("token_hash");
  #requestForm = document.getElementById("requestResetForm");
  #confirmForm = document.getElementById("confirmResetForm");
  #status = document.getElementById("resetStatus");

  start() {
    if (window.location.hash) {
      window.history.replaceState(null, "", window.location.pathname);
      if (!this.#token) this.#show("This reset link is invalid. Request a new link.", true);
    }
    this.#requestForm.hidden = Boolean(this.#token);
    this.#confirmForm.hidden = !this.#token;
    document.getElementById("newResetLink").hidden = !this.#token;
    this.#requestForm.addEventListener("submit", (event) => this.#request(event));
    this.#confirmForm.addEventListener("submit", (event) => this.#confirm(event));
  }

  #request(event) {
    event.preventDefault();
    const email = document.getElementById("resetEmail").value.trim();
    return this.#submit(this.#requestForm, "/api/auth/reset-password", { email });
  }

  async #confirm(event) {
    event.preventDefault();
    const newPassword = document.getElementById("resetPassword").value;
    if (newPassword !== document.getElementById("confirmResetPassword").value) {
      this.#show("The new passwords do not match.", true);
      return;
    }
    const complete = await this.#submit(this.#confirmForm, "/api/auth/reset-password/confirm", {
      tokenHash: this.#token, newPassword
    });
    if (complete) {
      this.#token = null;
      this.#confirmForm.reset();
      this.#confirmForm.hidden = true;
      document.getElementById("newResetLink").hidden = true;
      Session.logOut();
    }
  }

  async #submit(form, endpoint, data) {
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    this.#show("Please wait…");
    try {
      const reply = await this.#api.post(endpoint, data);
      this.#show(reply.message);
      return true;
    } catch (error) {
      this.#show(error.message, true);
      return false;
    } finally {
      button.disabled = false;
    }
  }

  #show(message, isError = false) {
    this.#status.textContent = message;
    this.#status.classList.toggle("error", isError);
    this.#status.hidden = false;
  }
}

new PasswordResetPage().start();
