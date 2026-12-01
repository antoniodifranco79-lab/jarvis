// Settings of the sales site. Fill these in when you are ready to sell (see the Fase 5 checklist):
// until payUrl is set, the buy button stays off; until seller and email are set, the legal pages show a draft notice.
window.AURORA_SITE = {
  demoUrl: "https://claude.ai/artifact/2j63YJ45NuEo1LNFbFsKX9", // the demo must be shared publicly from Claude's Share menu
  payUrl: "",      // Stripe Payment Link (https://buy.stripe.com/...), created by the account holder
  email: "",       // public support email
  seller: "",      // full name or company name of the account holder
  address: "",     // address of the seller
  vat: "",         // partita IVA
  launchPrice: 29, // price for the first launchSeats buyers, euro, VAT included
  price: 39,       // full price, euro, VAT included
  launchSeats: 100,
  activation: "1° febbraio 2027", // when the Pass opens
  validUntil: "30 giugno 2027",
};
