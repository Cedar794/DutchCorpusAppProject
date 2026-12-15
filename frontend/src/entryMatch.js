// Keep case-sensitive readings such as Schotten/schotten separate. Only
// retry lowercase for sentence-initial dotted forms, as in /lookup.
function matchTarget(entry, senseId, spelling) {
  const collocation = spelling && entry.phrases?.find(
    (phrase) => phrase.spelling === spelling && (!senseId || phrase.sense_id === senseId),
  );
  const findReading = (word) =>
    entry.readings?.find((item) => item.spelling === word && item.auto_select !== false)?.sense_id ||
    entry.forms?.items?.find((item) => item.form === word && item.sense_id)?.sense_id;
  const id = senseId || collocation?.sense_id || findReading(spelling) ||
    (spelling && spelling.endsWith(".") && findReading(spelling.toLowerCase()));
  return id ? { senseId: id, collocation: collocation || null } : null;
}

// Each navigation creates a new match, even when two searches resolve to the
// same sense. Appending examples keeps the current match and scroll position.
export function entryMatch(entry, senseId, spelling) {
  const target = matchTarget(entry, senseId, spelling);
  return target && entry.senses.items.some((s) => s.sense_id === target.senseId) ? target : null;
}

export function mergeSources(previous = [], next = []) {
  return Array.from(new Map([...previous, ...next].map((s) => [
    s.source_id ?? s.url ?? s.name, s,
  ])).values());
}

async function appendEntryPage(fetchPage, entry, group) {
  const current = entry[group], offset = current.next_offset;
  if (!Number.isInteger(offset) || offset !== current.items.length || offset <= 0)
    throw Error("词典已更新，请重新查询这个词。");
  const page = group === "forms" ? await fetchPage(0, 1, offset) : await fetchPage(offset, 50);
  const next = page[group];
  if (page.edition !== entry.edition || page.lemma_id !== entry.lemma_id ||
      next.offset !== offset || !next.items.length)
    throw Error("词典已更新，请重新查询这个词。");
  return {
    ...entry,
    sources: mergeSources(entry.sources, page.sources),
    [group]: { ...next, items: [...current.items, ...next.items] },
  };
}

// Read through the target on deep links, leaving ordinary lookups paginated.
// A removed meaning or a stale link must not highlight an unrelated one.
export async function loadMatchedEntry(fetchPage, senseId, spelling) {
  let entry = await fetchPage(0, senseId ? 50 : 10);
  // A later page might contain the spelling's sense or its homographs.
  if (spelling && spelling.toLowerCase() !== entry.lemma?.toLowerCase() &&
      !entry.phrases?.some((p) => p.spelling === spelling)) {
    while (entry.forms?.has_more && !entry.forms.items.some((f) => f.form === spelling))
      entry = await appendEntryPage(fetchPage, entry, "forms");
  }
  const target = matchTarget(entry, senseId, spelling);
  while (target && entry.senses.has_more &&
         !entry.senses.items.some((s) => s.sense_id === target.senseId)) {
    entry = await appendEntryPage(fetchPage, entry, "senses");
  }
  return { data: entry, match: entryMatch(entry, senseId, spelling) };
}

export function revealMatch(section, height) {
  if (!section) return;
  // A tall sense can't be centered without clipping the heading on mobile.
  section.scrollIntoView({ block: section.offsetHeight + 32 > height ? "start" : "center" });
}

// Keep the spelling the reader typed. For example, a link from "vissen"
// to "vis" should still be able to select "Vissen" or "vissen" on arrival.
export function alternateSpellings(entry, query) {
  const typed = query?.trim() || "";
  const key = typed.toLowerCase();
  if (key && key !== entry.lemma.toLowerCase()) {
    const forms = entry.forms?.items || [];
    const matched = forms.find((f) => f.form === typed) ||
      forms.find((f) => f.form.toLowerCase() === key);
    return { spelling: typed, words: matched?.alternatives || [] };
  }
  return {
    spelling: key === entry.lemma.toLowerCase() ? typed : entry.lemma,
    words: entry.alternatives || [],
  };
}
