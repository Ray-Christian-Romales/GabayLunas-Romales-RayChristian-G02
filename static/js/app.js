(function () {
  "use strict";

  // Clinical Light / Dark theme toggle
  var themeToggle = document.querySelector("[data-theme-toggle]");
  var root = document.documentElement;
  var applyTheme = function (theme) {
    root.setAttribute("data-theme", theme);
    if (themeToggle) {
      var isDark = theme === "dark";
      themeToggle.setAttribute("aria-pressed", isDark ? "true" : "false");
      themeToggle.setAttribute("title", isDark ? "Switch to light mode" : "Switch to dark mode");
    }
  };

  applyTheme(root.getAttribute("data-theme") === "dark" ? "dark" : "light");

  if (themeToggle) {
    themeToggle.addEventListener("click", function () {
      var nextTheme = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(nextTheme);
      try {
        localStorage.setItem("gabaylunas-theme", nextTheme);
      } catch (e) {
        // Ignore storage restrictions
      }
    });
  }

  // Responsive mobile navigation toggle
  var toggle = document.querySelector("[data-nav-toggle]");
  var nav = document.querySelector("[data-nav-menu]");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var isOpen = nav.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && nav.classList.contains("is-open")) {
        nav.classList.remove("is-open");
        toggle.setAttribute("aria-expanded", "false");
        toggle.focus();
      }
    });
  }

  // Live selected symptom count & clear-all helper on Gabay Symptom Checker
  var checker = document.querySelector("[data-symptom-checker]");
  if (checker) {
    var checkboxes = checker.querySelectorAll('input[type="checkbox"][name="symptoms"]');
    var countEl = checker.querySelector("[data-symptom-count]");
    var clearBtn = checker.querySelector("[data-symptom-clear]");

    var updateCount = function () {
      var selected = 0;
      for (var i = 0; i < checkboxes.length; i++) {
        if (checkboxes[i].checked) selected++;
      }
      if (countEl) {
        countEl.textContent = selected === 1 ? "1 symptom selected" : selected + " symptoms selected";
      }
      if (clearBtn) {
        clearBtn.hidden = selected === 0;
      }
    };

    for (var i = 0; i < checkboxes.length; i++) {
      checkboxes[i].addEventListener("change", updateCount);
    }
    if (clearBtn) {
      clearBtn.addEventListener("click", function () {
        for (var j = 0; j < checkboxes.length; j++) {
          checkboxes[j].checked = false;
        }
        updateCount();
      });
    }
    updateCount();
  }
})();
