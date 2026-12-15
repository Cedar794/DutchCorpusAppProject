import { entryHash } from "./useDictionary";
import { alternateSpellings } from "./entryMatch";
import { groupWordForms } from "./wordForms";
export function Icon({ kind = "arrow", ...props }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...props}
    >
      {kind === "search" ? (
        <>
          <circle cx="10.5" cy="10.5" r="6.5" />
          <path d="m16 16 4.5 4.5" />
        </>
      ) : kind === "home" ? (
        <>
          <path d="M3 10.5 12 3l9 7.5V21H3z" />
          <path d="M9 21V12h6v9M9 8h6" />
        </>
      ) : (
        <path d="M5 12h14m-6-6 6 6-6 6" />
      )}
    </svg>
  );
}
function Label({ label, children, as: Tag = "p", className = "", lang }) {
  return (
    <Tag className={"labeled " + className}>
      <span className="content-label">{label}</span>
      <span className="content-value" lang={lang}>
        {children}
      </span>
    </Tag>
  );
}
function Level({ level }) {
  return Number.isInteger(level) && level >= 1 && level <= 4 ? (
    <span className="level-badge">{"一二三四"[level - 1]}级词汇</span>
  ) : null;
}
function Examples({ items = [] }) {
  return items.map((item, i) => (
    <blockquote className="example" key={item.example_id || i}>
      <Label label="荷文例句" lang="nl">
        {item.ex_nl}
      </Label>
      {(item.translations || [])
        .filter((t) => t.lang === "zh" || t.lang === "en")
        .map((t, j) => (
          <Label
            key={j}
            label={t.lang === "zh" ? "中文例句翻译" : "英文例句翻译"}
            lang={t.lang === "zh" ? "zh-CN" : "en"}
            className="example-translation"
          >
            {t.translation}
          </Label>
        ))}
    </blockquote>
  ));
}
function More({ group, senseId, children, api }) {
  return (
    <button
      type="button"
      className="more-button"
      disabled={api.busy || api.wait > 0}
      onClick={() => api.more(group, senseId)}
    >
      {children}
      <span aria-hidden="true">＋</span>
    </button>
  );
}
function Extra({ title, children }) {
  return (
    <details className="entry-extra">
      <summary>
        {title}
        <span aria-hidden="true">＋</span>
      </summary>
      <div className="extra-body">{children}</div>
    </details>
  );
}
function translate(s, lang) {
  const t = (s.translations || []).find((t) => t.lang === lang);
  return t?.explanation || t?.gloss || s["translation_" + lang] || "";
}
function SourceLink({ url, children }) {
  return /^https?:\/\//i.test(url || "") ? (
    <a href={url} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  ) : (
    <span>{children}</span>
  );
}
function Source({ item, senses }) {
  const numbers = senses
    .filter((sense) => item.sense_ids?.includes(sense.sense_id) ||
      (item.source_id != null && sense.source_ids?.includes(item.source_id)))
    .map((sense) => String(sense.sense_no).padStart(2, "0"));
  const name = item.source_type === "aigc_derived"
    ? (/example/.test(item.source_key) ? "项目组编校的 AI 辅助例句" : "项目组编校的 AI 辅助释义")
    : item.source_key === "manual_vocab_levels_v1" ? "项目词汇分级表" : item.name;
  return (
    <p>
      <SourceLink url={item.url}>{name}</SourceLink>
      {!!numbers.length && <span> · 义项 {numbers.join("、")}</span>}
      {item.license && !["internal", "source-specific"].includes(item.license) && (
        <> · <SourceLink url={item.license_url}>{item.license}</SourceLink></>
      )}
      {item.attribution && !item.attribution.includes("/Users/") && <> — {item.attribution}</>}
    </p>
  );
}

function KeyForms({ groups }) {
  if (!groups.length) return null;
  return (
    <div className="key-forms">
      {groups.map(({ label, forms }) => (
        <span key={label}>{label} {forms.map((f, i) => (
          <span key={f.form}>
            {i > 0 && " / "}
            <b lang="nl">{f.form}</b>
            {f.qualifier}
          </span>
        ))}</span>
      ))}
    </div>
  );
}
function PhraseMeaning({ phrase }) {
  if (!phrase?.translation_zh || !phrase?.translation_en) return null;
  return (
    <div className="phrase-meaning">
      <Label label="荷语搭配" lang="nl"><strong>{phrase.spelling}</strong></Label>
      <Label label="搭配中译" lang="zh-CN">{phrase.translation_zh}</Label>
      <Label label="搭配英译" lang="en" className="english">{phrase.translation_en}</Label>
    </div>
  );
}
const relationLabels = {
  same_synset: "近义词",
  synonym: "近义词",
  family_head: "同词族",
  family_member: "同词族",
  collocation: "搭配词",
  related: "相关义项",
};
function WordLink({ item, api, source }) {
  const s = item.matched_sense || {};
  const phrase = item.matched_phrase;
  return (
    <a
      className="result-link"
      href={entryHash(item.lemma_id, api.view.q, api.mode, s.sense_id, phrase?.spelling)}
      onClick={(e) => api.follow(item, e)}
    >
      <div className="min-w-0">
        {source && (
          <p className="relation-source">
            <span lang="nl">{source.matched_sense?.display_lemma || source.lemma}</span>
            {source.matched_sense?.translation_zh && <>（{source.matched_sense.translation_zh}）</>}
            {" · "}{relationLabels[item.relation_type] || "相关词"}
          </p>
        )}
        <div className="word-title">
          <h2 lang="nl">{s.display_lemma || item.lemma}</h2>
          <Level level={item.level} />
        </div>
        <PhraseMeaning phrase={phrase} />
        {!phrase && s.translation_zh && (
          <Label label="中文释义" lang="zh-CN">
            {s.translation_zh}
          </Label>
        )}
        {!phrase && s.definition_nl && (
          <Label label="荷文释义" lang="nl">
            {s.definition_nl}
          </Label>
        )}
        {!phrase && s.translation_en && (
          <Label label="英文释义" lang="en" className="english">
            {s.translation_en}
          </Label>
        )}
      </div>
      <Icon />
    </a>
  );
}
function Entry({ api }) {
  const { data: d, q, back } = api.view,
    pos = [
      ...new Set(
        (d.parts_of_speech || []).map((p) => p.label_zh).filter(Boolean),
      ),
    ],
    articles = [
      ...new Set(
        (d.parts_of_speech || []).map((p) => p.article).filter(Boolean),
      ),
    ],
    hasReadings = !!d.readings?.length,
    alternatives = alternateSpellings(d, api.view.mode === "lookup" ? q : null),
    { highlights, details } = groupWordForms(d.forms?.items, d.lemma);
  return (
    <>
      <div className="result-label">
        <p>{q && q !== d.lemma ? `「${q}」的词条` : "词条详情"}</p>
        {back?.startsWith("#/betekenis") && <a href={back}>← 返回找词结果</a>}
      </div>
      <article className="word-entry">
        <header className="entry-heading">
          <div className="word-title">
            <h2 lang="nl">{d.display_lemma || d.lemma}</h2>
            <Level level={d.level} />
          </div>
          <div className="entry-meta">
            {pos.length > 0 && <span>词性：{pos.join(" · ")}</span>}
            {articles.length > 0 && pos.length === 1 && !hasReadings && (
              <span>冠词 <b lang="nl">{articles.join(" / ")}</b></span>
            )}
            {d.supplemental && <span>补充词条 · 未分级</span>}
            {d.cefr_level && <span>{d.cefr_level}</span>}
            {d.entry_kind === "unresolved" && <span>含义待核</span>}
          </div>
          <KeyForms groups={highlights} />
          {!!alternatives.words.length && (
            <nav className="alternative-words" aria-label="同形词条">
              <span>「<b lang="nl">{alternatives.spelling}</b>」也可查</span>
              {alternatives.words.map((word) => (
                <a
                  key={word.lemma_id}
                  href={entryHash(word.lemma_id, alternatives.spelling)}
                  lang="nl"
                >
                  {word.lemma}
                </a>
              ))}
            </nav>
          )}
        </header>
        <h3 className="section-heading">
          释义 <span>{d.senses?.total ?? 0} 个义项</span>
        </h3>
        {!d.senses?.items?.length && (
          <p className="usage">这个词的释义正在整理。</p>
        )}
        {(d.senses?.items || []).map((s, i) => {
          const zh = translate(s, "zh"),
            en = translate(s, "en"),
            matched = s.sense_id === api.view.match?.senseId,
            showArticle = s.article && (!articles.length || pos.length > 1 || hasReadings);
          return (
            <section
              className={matched ? "sense is-matched" : "sense"}
              key={s.sense_id}
              id={"sense-" + s.sense_id}
            >
              <span className="sense-number">
                {String(i + 1).padStart(2, "0")}
              </span>
              <div className="min-w-0">
                {(matched || pos.length > 1 || showArticle || s.display_lemma) && (
                  <span className="sense-pos">
                    {[matched && "匹配义项", s.pos_label_zh].filter(Boolean).join(" · ")}
                    {(showArticle || s.display_lemma) && (
                      <> · <span lang="nl">
                        {showArticle ? s.article + " " : ""}{s.display_lemma || d.lemma}
                      </span></>
                    )}
                  </span>
                )}
                {matched && <PhraseMeaning phrase={api.view.match.collocation} />}
                {zh && (
                  <Label as="h3" label="中文释义" lang="zh-CN">
                    {zh}
                  </Label>
                )}
                {s.definition_nl && (
                  <Label as={zh ? "p" : "h3"} label="荷文释义" lang="nl">
                    {s.definition_nl}
                  </Label>
                )}
                {!zh && !s.definition_nl && <h3>释义待补充</h3>}
                {en && (
                  <Label label="英文释义" lang="en" className="english">
                    {en}
                  </Label>
                )}
                {s.usage_note && (
                  <Label label="用法说明" className="usage">
                    {s.usage_note}
                  </Label>
                )}
                <Examples items={s.examples?.items} />
                {s.examples?.has_more && (
                  <More api={api} senseId={s.sense_id}>
                    更多例句
                  </More>
                )}
              </div>
            </section>
          );
        })}
        {d.senses?.has_more && (
          <More api={api} group="senses">
            更多释义
          </More>
        )}
        {(details.length > 0 || d.forms?.has_more) && (
          <Extra title={highlights.length ? "其余词形" : "词形"}>
            <div className="form-list">
              {details.map((f) => (
                <span className="form-token" key={f.form}>
                  <span lang="nl">{f.form}</span>
                  {f.display_label_zh && <small>{f.display_label_zh}</small>}
                </span>
              ))}
            </div>
            {d.forms.has_more && (
              <More api={api} group="forms">
                更多词形
              </More>
            )}
          </Extra>
        )}
        {!!d.expressions?.items?.length && (
          <Extra title="常用表达">
            {d.expressions.items.map((x, i) => (
              <div className="expression" key={i}>
                <Label as="h3" label="荷文表达" lang="nl">
                  {x.expression_nl}
                </Label>
                {(x.explanation_zh || x.gloss_zh) && (
                  <Label label="中文释义" lang="zh-CN">
                    {x.explanation_zh || x.gloss_zh}
                  </Label>
                )}
                {(x.explanation_en || x.gloss_en) && (
                  <Label label="英文释义" lang="en" className="english">
                    {x.explanation_en || x.gloss_en}
                  </Label>
                )}
                {x.example_nl && (
                  <Examples
                    items={[
                      {
                        ex_nl: x.example_nl,
                        translations: x.example_zh
                          ? [{ lang: "zh", translation: x.example_zh }]
                          : [],
                      },
                    ]}
                  />
                )}
              </div>
            ))}
            {d.expressions.has_more && (
              <More api={api} group="expressions">
                更多表达
              </More>
            )}
          </Extra>
        )}
        {!!d.corpus_examples?.items?.length && (
          <Extra title="语料例句">
            <p className="usage">来自真实语料，未按义项区分。例句中可能使用变位或其他词形。</p>
            <Examples items={d.corpus_examples.items} />
            {d.corpus_examples.has_more && (
              <More api={api} group="corpus_examples">
                更多语料例句
              </More>
            )}
          </Extra>
        )}
        {!!d.sources?.length && (
          <Extra title="来源与许可">
            <div className="sources">
              {d.edition && (
                <p>释义、译文和例句由 AI 辅助校订，部分内容经改写、合并或补充。以下列出所依据的资料及许可。</p>
              )}
              {d.sources.map((s, i) => (
                <Source item={s} senses={d.senses?.items || []} key={i} />
              ))}
            </div>
          </Extra>
        )}
      </article>
    </>
  );
}
export default function Results({ api }) {
  const v = api.view;
  if (!v) return null;
  return (
    <section className="results" aria-label="查询结果" aria-busy={api.busy}>
      {v.kind === "entry" ? (
        <Entry api={api} />
      ) : v.kind === "semantic" ? (
        <>
          <div className="result-label">
            <p>与「{v.q}」相关的词</p>
            <span>{v.data.results?.length || 0} 个结果</span>
          </div>
          <ul className="result-list">
            {(v.data.results || []).map((item, i) => (
              <li className="result-card" key={item.lemma_id || i}>
                <WordLink item={item} api={api} />
              </li>
            ))}
          </ul>
          {!v.data.results?.length && (
            <div className="empty-state">
              暂时没有找到合适的词，试着换一种描述。
            </div>
          )}
          {!!v.data.related_results?.length && (
            <Extra title="相关词">
              {v.data.related_results.map((item, i) => (
                <WordLink
                  key={item.lemma_id || i}
                  item={item}
                  api={api}
                  source={v.data.results.find((hit) =>
                    hit.lemma_id === item.source_result_lemma_id &&
                    hit.matched_sense?.sense_id === item.source_result_sense_id)}
                />
              ))}
            </Extra>
          )}
        </>
      ) : (
        <div className="empty-state">
          <h2>没有找到这个词</h2>
          <p>检查一下拼写，或切换「按意思找词」描述它。</p>
          {!!v.data.did_you_mean?.length && (
            <>
              <p>你是否想查：</p>
              <div className="candidate-list">
                {v.data.did_you_mean.map((item) => (
                  <a
                    key={item.lemma_id}
                    href={entryHash(item.lemma_id, item.lemma)}
                    onClick={(e) => api.follow(item, e)}
                  >
                    {item.lemma}
                  </a>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
}
