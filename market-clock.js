(() => {
  const badge = document.querySelector('[data-market-session]');
  if (!badge) return;
  const update = () => {
    const last = Date.parse(badge.dataset.marketChecked);
    const date = new Date();
    const local = new Date(date.valueOf()+8*3600000);
    const prior = Date.parse(badge.dataset.marketSession);
    const weekend = [0,6].includes(local.getUTCDay());
    if (date.valueOf()-last>6*3600000 || local.valueOf()-prior>4*86400000) {
      badge.textContent='Stale closing observation';
    } else if (weekend) {
      badge.textContent='Market closed for weekend';
    } else {
      badge.textContent='Daily closing observation';
    }
  };
  update();
  setInterval(update,60000);
})();
