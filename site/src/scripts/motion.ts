const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

if (!calm) {
  const observer = new IntersectionObserver(
    (entries) => {
      let order = 0;
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const element = entry.target as HTMLElement;
        element.style.setProperty("--order", String(order++));
        element.classList.replace("waiting", "revealed");
        observer.unobserve(element);
      }
    },
    { rootMargin: "0px 0px -8% 0px" },
  );

  for (const element of document.querySelectorAll<HTMLElement>("[data-reveal]")) {
    if (element.getBoundingClientRect().top < window.innerHeight) continue;
    element.classList.add("waiting");
    observer.observe(element);
  }
}

for (const element of document.querySelectorAll<HTMLElement>("[data-spotlight]")) {
  element.addEventListener("pointermove", (event) => {
    const box = element.getBoundingClientRect();
    element.style.setProperty("--x", `${event.clientX - box.left}px`);
    element.style.setProperty("--y", `${event.clientY - box.top}px`);
  });
}

const header = document.querySelector("body > header");
const settle = () => header?.classList.toggle("scrolled", window.scrollY > 8);
window.addEventListener("scroll", settle, { passive: true });
settle();

for (const menu of document.querySelectorAll<HTMLDetailsElement>("details[data-menu]")) {
  document.addEventListener("click", (event) => {
    if (!menu.contains(event.target as Node)) menu.open = false;
  });
  menu.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    menu.open = false;
    menu.querySelector("summary")?.focus();
  });
}
