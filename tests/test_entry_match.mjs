import { test } from "node:test";
import assert from "node:assert/strict";
import { alternateSpellings, entryMatch, loadMatchedEntry, revealMatch } from "../frontend/src/entryMatch.js";

const entry = {
  senses: { items: [{ sense_id: 1 }, { sense_id: 2 }] },
  phrases: [
    { spelling: "om de dag", sense_id: 1 },
    { spelling: "om de week", sense_id: 1 },
    { spelling: "om te", sense_id: 2 },
  ],
};

test("repeat lookups and collocations sharing a sense get a fresh scroll target", () => {
  const first = entryMatch(entry, 1, "om de dag");
  const repeat = entryMatch(entry, 1, "om de dag");
  const week = entryMatch(entry, null, "om de week");
  assert.notEqual(first, repeat);
  assert.deepEqual(first, repeat);
  assert.equal(week.senseId, first.senseId);
  assert.equal(week.collocation.spelling, "om de week");
  assert.equal(first.collocation.spelling, "om de dag");
});

test("a stale deep link cannot attach a phrase to a different sense", () => {
  assert.deepEqual(entryMatch(entry, 2, "om de dag"), { senseId: 2, collocation: null });
  assert.equal(entryMatch(entry, 99, "om de dag"), null);
  assert.equal(entryMatch(entry, null, "om"), null);
});

test("case readings and linked forms lead to the correct visible meaning", () => {
  const word = {
    ...entry, readings: [{ spelling: "Schot", sense_id: 1 }],
    forms: { items: [{ form: "schotten", sense_id: 2 }] },
  };
  assert.equal(entryMatch(word, null, "Schot").senseId, 1);
  assert.equal(entryMatch(word, null, "schotten").senseId, 2);
  assert.equal(entryMatch(word, null, "schot"), null);
});

test("keep the heading of a tall sense visible and center a short one", () => {
  const calls = [];
  const section = { offsetHeight: 614, scrollIntoView: ({ block }) => calls.push(block) };
  revealMatch(section, 645);
  revealMatch(section, 646);
  revealMatch(null, 700);
  assert.deepEqual(calls, ["start", "center"]);
});

test("legacy dotted links fold case only after an exact reading check", () => {
  const word = { ...entry, readings: [
    { spelling: "ma.", sense_id: 1 }, { spelling: "MA.", sense_id: 2 },
  ] };
  assert.equal(entryMatch(word, null, "Ma.").senseId, 1);
  assert.equal(entryMatch(word, null, "MA.").senseId, 2);
  assert.equal(entryMatch(word, null, "Ma"), null);
});

test("follow an exact reading past the first page and preserve its index", async () => {
  const calls = [];
  const all = Array.from({ length: 72 }, (_, i) => ({ sense_id: i + 1 }));
  const fetchPage = async (offset, limit) => {
    calls.push([offset, limit]);
    return { edition: "A", lemma_id: 81,
      readings: [{ spelling: "vr.", sense_id: 55 }],
      senses: { items: all.slice(offset, offset + limit), offset,
        has_more: offset + limit < 72, next_offset: offset + limit },
    };
  };
  const first = await loadMatchedEntry(fetchPage, null, "Vr.");
  assert.deepEqual(calls.splice(0), [[0, 10], [10, 50]]);
  assert.equal(first.match.senseId, 55);
  assert.deepEqual(first.data.senses.items, all.slice(0, 60));
  assert.equal(first.data.senses.next_offset, 60);
  const explicit = await loadMatchedEntry(fetchPage, 71);
  assert.deepEqual(calls.splice(0), [[0, 50], [50, 50]]);
  assert.equal(explicit.match.senseId, 71);
  assert.deepEqual(explicit.data.senses.items, all);
  assert.equal((await loadMatchedEntry(fetchPage, null, "vrij")).match, null);
  assert.deepEqual(calls.splice(0), [[0, 10]]);
  assert.equal((await loadMatchedEntry(fetchPage, 99)).match, null);
  await assert.rejects(loadMatchedEntry(async (off, lim) => ({
    ...await fetchPage(off, lim), edition: off ? "B" : "A",
  }), 51), /词典已更新/);
});

test("form-specific alternatives preserve spelling and do not leak to unrelated queries", () => {
  const word = {
    lemma: "aanstaande",
    alternatives: [{ lemma_id: 1, lemma: "aanstaan" }],
    forms: { items: [{ form: "aanstaand", alternatives: [{ lemma_id: 2, lemma: "other" }] }] },
  };
  assert.deepEqual(alternateSpellings(word, "Aanstaand"), {
    spelling: "Aanstaand", words: word.forms.items[0].alternatives,
  });
  assert.equal(alternateSpellings(word, "aanstaande").words, word.alternatives);
  assert.equal(alternateSpellings(word, null).spelling, "aanstaande");
  assert.deepEqual(alternateSpellings(word, "aanstaande vrijdag"), {
    spelling: "aanstaande vrijdag", words: [],
  });
  assert.deepEqual(alternateSpellings({ lemma: "vis" }, "Vissen").words, []);
});

test("unambiguous phrases and inflections do not inherit their headword's alternatives", () => {
  const word = {
    lemma: "zat", alternatives: [{ lemma: "zitten" }, { lemma: "zaterdag" }],
    forms: { items: [{ form: "zatte", sense_id: 2 }] },
  };
  assert.deepEqual(alternateSpellings(word, "ik ben het zat").words, []);
  assert.deepEqual(alternateSpellings(word, "zatte").words, []);
  assert.deepEqual(alternateSpellings(word, "Zat").words, word.alternatives);
});

test("a late spelling selects its sense, keeps its links, and merges all sources once", async () => {
  const calls = [];
  const alternatives = [{ lemma_id: 4, lemma: "vis" }];
  const forms = Array.from({ length: 50 }, (_, i) => ({ form: "other" + i }));
  forms.push({ form: "vissen", sense_id: 11, alternatives });
  const senses = Array.from({ length: 11 }, (_, i) => ({ sense_id: i + 1 }));
  const fetchPage = async (offset, limit, f = 0) => {
    calls.push([offset, limit, f]);
    return {
      lemma_id: 7, edition: "A", lemma: "test",
      forms: { offset: f, items: forms.slice(f, f + 50), has_more: !f, next_offset: 50 },
      senses: { offset, items: senses.slice(offset, offset + limit),
        has_more: offset + limit < 11, next_offset: offset + limit },
      sources: [{ source_id: 1 }, { source_id: f ? 2 : offset ? 3 : 1 }],
    };
  };
  const { data, match } = await loadMatchedEntry(fetchPage, null, "vissen");
  assert.deepEqual(calls.splice(0), [[0, 10, 0], [0, 1, 50], [10, 50, 0]]);
  assert.equal(match.senseId, 11);
  assert.deepEqual(alternateSpellings(data, "vissen").words, alternatives);
  assert.deepEqual(data.sources.map((s) => s.source_id), [1, 2, 3]);
  await loadMatchedEntry(fetchPage, null, "test");
  assert.deepEqual(calls.splice(0), [[0, 10, 0]]);
  await assert.rejects(loadMatchedEntry(async (off, lim, f) => ({
    ...await fetchPage(off, lim, f), edition: f ? "B" : "A",
  }), null, "vissen"), /词典已更新/);
});

test("a nominalised adjective is labelled but not selected until its phrase is requested", () => {
  const word = {
    ...entry, readings: [{ spelling: "vervelende", sense_id: 2, auto_select: false }],
    phrases: [{ spelling: "het vervelende", sense_id: 2 }],
  };
  assert.equal(entryMatch(word, null, "vervelende"), null);
  assert.equal(entryMatch(word, 2, "vervelende").senseId, 2);
  assert.equal(entryMatch(word, null, "het vervelende").senseId, 2);
});
