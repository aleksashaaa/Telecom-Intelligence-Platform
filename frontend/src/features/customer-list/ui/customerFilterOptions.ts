export const RISK_OPTIONS = ["Low", "Medium", "High"].map((value) => ({
  value,
  label: value,
  text: value,
}));

export const CONTRACT_TYPE_OPTIONS = [
  "Month-to-month",
  "One year",
  "Two year",
].map((value) => ({ value, label: value, text: value }));
