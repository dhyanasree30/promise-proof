
document.addEventListener("DOMContentLoaded", () => {
  const page = document.querySelector(".page");
  const currentPath = window.location.pathname.replace(/\/+$/, "") || "/";

  document.querySelectorAll(".nav-link").forEach((link) => {
    const targetPath =
      new URL(link.href, window.location.origin).pathname.replace(/\/+$/, "") || "/";

    const active = targetPath === currentPath;
    link.classList.toggle("active", active);

    if (active) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  });

  document.querySelectorAll("a[data-transition]").forEach((link) => {
    link.addEventListener("click", (event) => {
      const target = new URL(link.href, window.location.origin);

      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.ctrlKey ||
        event.metaKey ||
        event.shiftKey ||
        event.altKey ||
        target.origin !== window.location.origin ||
        target.pathname === window.location.pathname ||
        link.target === "_blank" ||
        link.hasAttribute("download")
      ) {
        return;
      }

      event.preventDefault();

      if (!page || matchMedia("(prefers-reduced-motion: reduce)").matches) {
        window.location.assign(target.href);
        return;
      }

      page.classList.add("leaving");

      window.setTimeout(() => {
        window.location.assign(target.href);
      }, 180);
    });
  });
});
