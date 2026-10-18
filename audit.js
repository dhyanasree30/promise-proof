
document.addEventListener("DOMContentLoaded", () => {
  const input = document.getElementById("ad_image");
  const zone = document.getElementById("uploadZone");
  const title = document.getElementById("uploadTitle");
  const description = document.getElementById("uploadDescription");
  const form = document.getElementById("auditForm");
  const button = document.getElementById("analyzeBtn");

  if (!input || !zone) return;

  const allowedTypes = [
    "image/png",
    "image/jpeg",
    "image/webp"
  ];

  function showFile(file) {
    if (!file) return;

    if (!allowedTypes.includes(file.type)) {
      input.value = "";
      title.textContent = "Unsupported file type";
      description.textContent = "Choose a PNG, JPG or WEBP image.";
      return;
    }

    if (file.size > 8 * 1024 * 1024) {
      input.value = "";
      title.textContent = "Image is too large";
      description.textContent = "Choose an image smaller than 8 MB.";
      return;
    }

    title.textContent = file.name;
    description.textContent =
      `${(file.size / 1024).toFixed(1)} KB · Ready to upload`;
  }

  input.addEventListener("change", () => {
    showFile(input.files[0]);
  });

  ["dragenter", "dragover"].forEach((eventName) => {
    zone.addEventListener(eventName, (event) => {
      event.preventDefault();
      zone.classList.add("dragging");
    });
  });

  ["dragleave", "drop"].forEach((eventName) => {
    zone.addEventListener(eventName, (event) => {
      event.preventDefault();
      zone.classList.remove("dragging");
    });
  });

  zone.addEventListener("drop", (event) => {
    const file = event.dataTransfer.files[0];
    if (!file) return;

    try {
      const transfer = new DataTransfer();
      transfer.items.add(file);
      input.files = transfer.files;
      showFile(file);
    } catch {
      title.textContent = "Use the upload button to select your image";
    }
  });

  if (form && button) {
    form.addEventListener("submit", (event) => {
      if (!form.checkValidity()) {
        event.preventDefault();
        form.reportValidity();
        return;
      }

      button.disabled = true;
      button.innerHTML = "Analyzing your claims… <span>⏳</span>";
      button.style.opacity = "0.75";
    });
  }
});
