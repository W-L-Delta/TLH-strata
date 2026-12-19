/* Apply a saved colour mode before the first paint.  The default is TLH's
   light white + blue look; the toggle in the top bar switches to dark. */
(function () {
  try {
    var saved = localStorage.getItem("tlh-strata-theme");
    if (saved === "dark" || saved === "light") document.documentElement.dataset.theme = saved;
  } catch (e) { /* storage may be disabled */ }
})();
