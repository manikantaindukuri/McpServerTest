// Reload when something changed, so you can watch an agent work.
// Wait if the user is in the middle of typing.
const shown = document.body.dataset.latest;
const typing = () => [...document.querySelectorAll("input:not([type=hidden])")]
  .some((field) => field.value !== field.defaultValue);

setInterval(async () => {
  try {
    const response = await fetch("/latest");
    if (response.redirected) return;
    const { id } = await response.json();
    if (String(id) !== shown && !typing()) location.reload();
  } catch {
    // The website is stopped. Try again on the next tick.
  }
}, 2000);
