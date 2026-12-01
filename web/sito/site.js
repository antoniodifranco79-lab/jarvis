// Applies config.js to the pages: demo link, prices, buy button, seller data, draft notices, the withdrawal form.
(() => {
  const C = window.AURORA_SITE || {};
  const $$ = (sel) => [...document.querySelectorAll(sel)];
  const httpsOnly = (u) => (typeof u === "string" && /^https:\/\//.test(u) ? u : "");
  const email = typeof C.email === "string" && /^[^\s@<>"]+@[^\s@<>"]+\.[a-z]{2,}$/i.test(C.email) ? C.email : "";
  const euro = (n) => `${n} €`;
  const ready = !!(C.seller && C.vat && email);

  const demo = httpsOnly(C.demoUrl);
  $$("[data-demo]").forEach((a) => { if (demo) a.href = demo; });

  // prices
  const launch = Number(C.launchPrice) || 0, full = Number(C.price) || 0;
  $$("[data-now]").forEach((el) => { el.textContent = euro(launch || full); });
  $$("[data-was]").forEach((el) => { el.textContent = launch && launch < full ? euro(full) : ""; });
  $$("[data-terms]").forEach((el) => {
    el.textContent = (launch && launch < full ? `Prezzo per i primi ${C.launchSeats || 100} studenti, poi ${euro(full)}. ` : "") + `Un pagamento solo, valido fino al ${C.validUntil || "giorno dell'esame"}.`;
  });

  // buy button: on only with a payment link and the seller's data
  const pay = httpsOnly(C.payUrl);
  $$("[data-buy]").forEach((a) => {
    if (pay && ready) { a.href = pay; a.removeAttribute("aria-disabled"); a.textContent = "Acquista il Pass"; a.target = "_blank"; a.rel = "noopener"; return; }
    if (email) { a.href = `mailto:${email}?subject=${encodeURIComponent("Avvisami quando apre il Pass Orale")}`; a.removeAttribute("aria-disabled"); a.className = "btn btn-line"; a.textContent = `Avvisami quando apre (${C.activation || "a breve"})`; return; }
    a.textContent = `In vendita dal ${C.activation || "lancio"}`; a.addEventListener("click", (e) => e.preventDefault());
  });

  // seller line in the footer, seller data in the legal pages
  const sellerText = ready ? `Venduto da ${C.seller}${C.address ? ", " + C.address : ""}, P. IVA ${C.vat}. Contatti: ${email}` : "Dati del venditore in arrivo.";
  $$("[data-seller-line]").forEach((el) => { el.textContent = sellerText; });
  $$("[data-seller]").forEach((el) => { el.textContent = C.seller || "[nome e cognome o ragione sociale del titolare]"; });
  $$("[data-address]").forEach((el) => { el.textContent = C.address || "[indirizzo]"; });
  $$("[data-vat]").forEach((el) => { el.textContent = C.vat || "[partita IVA]"; });
  $$("[data-email]").forEach((el) => { el.textContent = email || "[email di supporto]"; if (email && el.tagName === "A") el.href = "mailto:" + email; });
  $$("[data-price-full]").forEach((el) => { el.textContent = euro(full); });
  $$("[data-price-launch]").forEach((el) => { el.textContent = euro(launch || full); });
  $$("[data-activation]").forEach((el) => { el.textContent = C.activation || "[data di attivazione]"; });
  $$("[data-valid]").forEach((el) => { el.textContent = C.validUntil || "[data di scadenza]"; });
  $$("[data-draft]").forEach((el) => { el.classList.toggle("hidden", ready); });

  // withdrawal: "Recedi dal contratto qui" -> the form -> "Conferma recesso" -> email to the seller and a receipt to keep
  const form = document.getElementById("recessoForm");
  if (form) {
    const off = document.getElementById("recessoOff"), done = document.getElementById("recessoDone");
    if (!email) { form.classList.add("hidden"); off.classList.remove("hidden"); return; }
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const v = (id) => String(document.getElementById(id).value || "").trim().slice(0, 200);
      const when = new Date().toLocaleString("it-IT", { dateStyle: "long", timeStyle: "short" });
      const body = [`Dichiaro di recedere dal contratto di acquisto del Pass Orale.`, ``, `Nome e cognome: ${v("rName")}`, `Email usata per l'acquisto: ${v("rEmail")}`, `Numero della ricevuta: ${v("rOrder") || "non indicato"}`, `Data dell'acquisto: ${v("rDate") || "non indicata"}`, ``, `Richiesta inviata il ${when}.`].join("\n");
      done.querySelector("[data-receipt]").textContent = body;
      done.classList.remove("hidden"); form.classList.add("hidden");
      window.location.href = `mailto:${email}?subject=${encodeURIComponent("Recesso dal contratto: Pass Orale")}&body=${encodeURIComponent(body)}`;
      const keep = document.getElementById("recessoSave");
      keep.onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([body], { type: "text/plain" })); a.download = "recesso-pass-orale.txt"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); };
    });
  }
})();
