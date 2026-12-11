(function () {
  var cfg = window.DADMODE || {};
  var forms = document.querySelectorAll("form.waitlist");
  var emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  forms.forEach(function (form) {
    var input = form.querySelector('input[type="email"]');
    var trap = form.querySelector('input[name="company"]');
    var button = form.querySelector("button");
    var msg = form.parentNode.querySelector(".form-msg");

    function say(text, kind) {
      if (!msg) return;
      msg.textContent = text;
      msg.className = "form-msg" + (kind ? " " + kind : "");
    }

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var email = (input.value || "").trim().toLowerCase();
      if (!emailOk.test(email)) { say("That email doesn't look right. Mind checking it?", "err"); return; }
      if (trap && trap.value) { say("You're on the list. We'll email you at launch.", "ok"); return; }

      function done() {
        form.reset();
        say("You're on the list. We'll email you once, at launch.", "ok");
      }
      function failed() {
        say("Something went wrong on our end. Please try again in a minute.", "err");
      }

      if (cfg.waitlistScriptUrl) {
        button.disabled = true;
        say("Adding you...");
        // Google Apps Script doesn't send CORS headers, so this is a "no-cors" request:
        // the browser delivers it but can't read the reply. A network error still rejects.
        fetch(cfg.waitlistScriptUrl, {
          method: "POST",
          mode: "no-cors",
          body: new URLSearchParams({ email: email, source: form.getAttribute("data-source") || "site" })
        }).then(done, failed).finally(function () { button.disabled = false; });
        return;
      }

      if (!cfg.supabaseUrl || !cfg.supabaseAnonKey) {
        var to = cfg.supportEmail && cfg.supportEmail.indexOf("@") > 0 ? cfg.supportEmail : "";
        if (!to) { say("The waitlist opens very soon. Check back shortly.", "err"); return; }
        window.location.href = "mailto:" + to +
          "?subject=" + encodeURIComponent("Add me to the Dad Mode waitlist") +
          "&body=" + encodeURIComponent("Please add " + email + " to the Dad Mode launch list.");
        say("Your email app should open. Hit send and you're in.", "ok");
        return;
      }

      button.disabled = true;
      say("Adding you...");
      fetch(cfg.supabaseUrl.replace(/\/$/, "") + "/rest/v1/waitlist", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "apikey": cfg.supabaseAnonKey,
          "Authorization": "Bearer " + cfg.supabaseAnonKey,
          "Prefer": "return=minimal"
        },
        body: JSON.stringify({ email: email, source: form.getAttribute("data-source") || "site" })
      }).then(function (res) {
        // 409 means this email is already on the list, which is a success for the visitor.
        if (res.ok || res.status === 409) {
          done();
        } else {
          throw new Error("HTTP " + res.status);
        }
      }).catch(failed).finally(function () {
        button.disabled = false;
      });
    });
  });
})();
