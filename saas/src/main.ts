const consoleUrl = import.meta.env.VITE_CONSOLE_URL || "/console/";

for (const link of document.querySelectorAll<HTMLAnchorElement>("[data-console-link]")) {
  link.href = consoleUrl;
}

// Keep external console links explicit for screen readers and previews.
for (const link of document.querySelectorAll<HTMLAnchorElement>('a[href^="http"]')) {
  if (link.host !== window.location.host) {
    link.setAttribute("rel", "noopener");
  }
}

// Mark the section in view without touching the scroll.
const sectionLinks = new Map<string, HTMLAnchorElement>();
for (const link of document.querySelectorAll<HTMLAnchorElement>('.nav__links a[href^="#"]')) {
  const id = link.getAttribute("href")?.slice(1);
  if (id) sectionLinks.set(id, link);
}

const sections = [...document.querySelectorAll<HTMLElement>("main > section[id]")];
if (sections.length && "IntersectionObserver" in window) {
  const setCurrent = (id: string | null) => {
    for (const [sectionId, link] of sectionLinks) {
      if (sectionId === id) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
  };

  const observer = new IntersectionObserver(
    (entries) => {
      const visible = entries
        .filter((entry) => entry.isIntersecting)
        .sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
      if (visible) setCurrent(visible.target.id);
    },
    { rootMargin: "-35% 0px -55% 0px", threshold: [0, 0.25, 0.5, 0.75, 1] },
  );

  for (const section of sections) observer.observe(section);
}

// Load the YouTube player only after a click: no third-party requests until the visitor opts in.
for (const player of document.querySelectorAll<HTMLElement>(".ip-demo__player[data-video-id]")) {
  const button = player.querySelector<HTMLButtonElement>(".ip-demo__play");
  const id = player.dataset.videoId;
  if (!button || !id) continue;
  button.addEventListener("click", () => {
    const frame = document.createElement("iframe");
    frame.src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(id)}?autoplay=1&rel=0&modestbranding=1`;
    frame.title = "IncidentPilot AI demo video";
    frame.allow = "accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture; fullscreen";
    frame.allowFullscreen = true;
    frame.referrerPolicy = "strict-origin-when-cross-origin";
    button.replaceWith(frame);
    frame.focus();
  });
}
