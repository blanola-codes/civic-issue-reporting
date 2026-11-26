// Small front-end helpers for CivicConnect (plain JavaScript, no libraries)
document.addEventListener("DOMContentLoaded", function () {
  // Mobile menu toggle
  var toggle = document.querySelector(".nav-toggle");
  var links = document.getElementById("nav-links");
  if (toggle && links) {
    toggle.addEventListener("click", function () {
      var open = links.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // Close flash messages (and auto-hide success messages)
  document.querySelectorAll(".flash").forEach(function (box) {
    var close = box.querySelector(".flash-close");
    if (close) close.addEventListener("click", function () { box.remove(); });
    if (box.classList.contains("success")) {
      setTimeout(function () { box.remove(); }, 6000);
    }
  });

  // Live character counter for long text boxes
  document.querySelectorAll("textarea[data-counter]").forEach(function (area) {
    var max = parseInt(area.getAttribute("data-counter"), 10);
    var out = document.querySelector('[data-counter-for="' + area.id + '"]');
    if (!out) return;
    function update() { out.textContent = area.value.length + " / " + max + " characters"; }
    area.addEventListener("input", update);
    update();
  });

  // Photo preview before upload
  var photo = document.getElementById("photo");
  var preview = document.getElementById("photo-preview");
  if (photo && preview) {
    photo.addEventListener("change", function () {
      var file = photo.files && photo.files[0];
      if (!file) { preview.hidden = true; return; }
      if (file.size > 4 * 1024 * 1024) {
        alert("This photo is larger than 4 MB. Please choose a smaller one.");
        photo.value = "";
        preview.hidden = true;
        return;
      }
      preview.src = URL.createObjectURL(file);
      preview.hidden = false;
    });
  }

  // Ask before destructive actions
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (!confirm(form.getAttribute("data-confirm"))) e.preventDefault();
    });
  });

  // Stop double submissions
  document.querySelectorAll("form").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (e.defaultPrevented) return;
      var btn = form.querySelector('button[type="submit"].btn');
      if (btn) { setTimeout(function () { btn.disabled = true; }, 0); }
    });
  });
});
