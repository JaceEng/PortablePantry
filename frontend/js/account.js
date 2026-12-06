"use strict";
/* Account page: 3.1.14 Edit Account, 3.1.11 Reset Account, 3.1.3 Delete Account,
   3.1.15 Change Password, and the profile display name. Uses ApiClient and Session from core.js. */

const $ = (id) => document.getElementById(id);

/** Account, profile and password requests. */
class AccountService {
  #api;
  constructor(api) { this.#api = api; }
  load() { return this.#api.get("/api/account/profile"); }
  edit(username, email) { return this.#api.put("/api/account/edit", { username, email }); }
  changePassword(oldPassword, newPassword) { return this.#api.post("/api/auth/change-password", { oldPassword, newPassword }); }
  updateDisplayName(displayName) { return this.#api.put("/api/account/profile", { displayName }); }
  reset() { return this.#api.post("/api/account/reset"); }
  remove() { return this.#api.delete("/api/account/delete"); }
}

class AccountPage {
  #service = new AccountService(new ApiClient());
  #busy = false;

  async start() {
    if (!Session.isLoggedIn) return this.#leave();
    let account;
    try {
      account = await this.#service.load();
    } catch (err) {
      if (err.status === 401) return this.#leave();
      $("status").textContent = "Could not load your account. " + err.message;
      $("status").className = "error";
      return;
    }
    this.#show(account);
    $("status").hidden = true;
    $("account").hidden = false;

    $("accountForm").addEventListener("submit", (e) => { e.preventDefault(); this.#editAccount(); });
    $("passwordForm").addEventListener("submit", (e) => { e.preventDefault(); this.#changePassword(); });
    $("profileForm").addEventListener("submit", (e) => { e.preventDefault(); this.#saveDisplayName(); });
    $("resetBtn").addEventListener("click", () => this.#reset());
    $("deleteBtn").addEventListener("click", () => this.#delete());
  }

  /** Not logged in (or the session expired): go to the log-in screen. */
  #leave() {
    Session.logOut();
    window.location.href = "index.html";
  }

  #show(account) {
    $("usernameInput").value = account.username || "";
    $("emailInput").value = account.email || "";
    $("displayNameInput").value = account.displayName || "";
    const allergies = account.allergies?.length ? account.allergies.join(", ") : "none";
    const diets = account.dietaryRestrictions?.length ? account.dietaryRestrictions.join(", ") : "none";
    $("preferencesSummary").textContent =
      `Saved allergies: ${allergies}. Saved dietary restrictions: ${diets}. Change them on the recipes page.`;
  }

  #status(id, message, isError = false) {
    $(id).textContent = message;
    $(id).className = "account-status" + (isError ? " error" : "");
  }

  async #run(statusId, task) {
    if (this.#busy) return;
    this.#busy = true;
    document.querySelectorAll("#account button").forEach((b) => (b.disabled = true));
    this.#status(statusId, "Saving...");
    try {
      this.#status(statusId, await task());
    } catch (err) {
      if (err.status === 401) return this.#leave();
      this.#status(statusId, err.message, true);
    } finally {
      this.#busy = false;
      document.querySelectorAll("#account button").forEach((b) => (b.disabled = false));
    }
  }

  #editAccount() {
    const username = $("usernameInput").value.trim();
    const email = $("emailInput").value.trim();
    if (!username) return this.#status("accountStatus", "Enter a username.", true);
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return this.#status("accountStatus", "Enter a valid email address.", true);
    return this.#run("accountStatus", async () => {
      const reply = await this.#service.edit(username, email);
      Session.logIn({ token: Session.token, username: reply.username });
      Session.markWelcomed();
      $("usernameInput").value = reply.username;
      $("emailInput").value = reply.email;
      return "Account details saved.";
    });
  }

  #changePassword() {
    const oldPassword = $("oldPasswordInput").value;
    const newPassword = $("newPasswordInput").value;
    if (newPassword !== $("confirmPasswordInput").value) {
      return this.#status("passwordStatus", "The new passwords do not match.", true);
    }
    return this.#run("passwordStatus", async () => {
      const reply = await this.#service.changePassword(oldPassword, newPassword);
      $("passwordForm").reset();
      window.alert(reply.message);
      this.#leave();
      return reply.message;
    });
  }

  #saveDisplayName() {
    const displayName = $("displayNameInput").value.trim();
    if (!displayName) return this.#status("profileStatus", "Enter a display name.", true);
    return this.#run("profileStatus", async () => {
      this.#show({ ...(await this.#service.updateDisplayName(displayName)),
        username: $("usernameInput").value, email: $("emailInput").value });
      return "Display name saved.";
    });
  }

  #reset() {
    if (!window.confirm("Reset your account? All of your saved data will be cleared. Your login stays.")) return;
    return this.#run("dangerStatus", async () => {
      const reply = await this.#service.reset();
      sessionStorage.removeItem("portablePantry.recipeView");
      this.#show(await this.#service.load());
      return reply.message;
    });
  }

  #delete() {
    if (!window.confirm("Delete your account permanently? This cannot be undone.")) return;
    return this.#run("dangerStatus", async () => {
      await this.#service.remove();
      Session.logOut();
      window.alert("Your account was deleted.");
      window.location.href = "index.html";
      return "Account deleted.";
    });
  }
}

new AccountPage().start();
