// Labels may contain several roles for one spelling. The punctuation inside
// a usage qualifier is part of its meaning, not a separator between roles.
const priority = ["复数", "过去式", "过去分词"];

export function groupWordForms(items = [], lemma = "") {
  const details = [];
  const groups = new Map();
  for (const form of items) {
    const label = form.display_label_zh || "";
    if (label === "词头" && form.form === lemma) continue;
    const role = label.replace(/^词头、/, "").replace(/（[^）]*）$/, "");
    const rank = priority.findIndex((name) => role.split("、").includes(name));
    const qualifier = label.match(/（[^）]*）$/)?.[0] || "";
    if (rank < 0 || /^（(?:从句|gij|旧)/.test(qualifier)) {
      details.push(form);
      continue;
    }
    if (!groups.has(role)) groups.set(role, { label: role, rank, forms: [] });
    groups.get(role).forms.push({ form: form.form, qualifier });
  }
  return {
    highlights: [...groups.values()].sort((a, b) => a.rank - b.rank),
    details,
  };
}
