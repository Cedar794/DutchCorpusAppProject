import { test } from "node:test";
import assert from "node:assert/strict";
import { groupWordForms } from "../frontend/src/wordForms.js";

const form = (word, role) => ({ form: word, display_label_zh: role });

test("a combined present and participle is visible once, including both roles", () => {
  const items = [
    form("beslissen", "词头"), form("beslist", "现在时、过去分词"),
    form("besliste", "过去式"), form("beslisten", "过去式复数"),
  ];
  const { highlights, details } = groupWordForms(items, "beslissen");
  assert.deepEqual(highlights.map((g) => g.label), ["过去式", "现在时、过去分词"]);
  assert.deepEqual(highlights.flatMap((g) => g.forms.map((f) => f.form)), ["besliste", "beslist"]);
  assert.deepEqual(details, [items[3]]);
});

test("preserve case, specific meanings and nonstandard variants without duplicate groups", () => {
  const { highlights, details } = groupWordForms([
    form("Belg", "词头"), form("Belgen", "复数（比利时人）"),
    form("belgen", "复数（挽马）"), form("other", "复数（旧称、方言）"),
  ], "Belg");
  assert.deepEqual(highlights[0].forms, [
    { form: "Belgen", qualifier: "（比利时人）" },
    { form: "belgen", qualifier: "（挽马）" },
  ]);
  assert.equal(details[0].form, "other");
  assert.deepEqual(groupWordForms([form("men", "词头")], "men"), { highlights: [], details: [] });
});

test("a headword that is also an inflection retains its grammatical role", () => {
  const { highlights } = groupWordForms([form("voorkomen", "词头、过去分词（预防）")], "voorkomen");
  assert.equal(highlights[0].label, "过去分词");
  assert.deepEqual(highlights[0].forms, [{form: "voorkomen", qualifier: "（预防）"}]);
});
