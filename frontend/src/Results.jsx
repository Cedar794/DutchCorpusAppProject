import { entryHash } from "./useDictionary";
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
function WordLink({ item, api }) {
  const s = item.matched_sense || {};
  return (
    <a
      className="result-link"
      href={entryHash(item.lemma_id, api.view.q, api.mode, s.sense_id)}
      onClick={(e) => api.follow(item, e)}
    >
      <div className="min-w-0">
        <div className="word-title">
          <h2 lang="nl">{item.lemma}</h2>
          <Level level={item.level} />
        </div>
        {s.translation_zh && (
          <Label label="中文释义" lang="zh-CN">
            {s.translation_zh}
          </Label>
        )}
        {s.definition_nl && (
          <Label label="荷文释义" lang="nl">
            {s.definition_nl}
          </Label>
        )}
        {s.translation_en && (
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
    ];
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
            {articles.length > 0 && <span>冠词：{articles.join(" / ")}</span>}
            {d.cefr_level && <span>{d.cefr_level}</span>}
            {d.entry_kind === "unresolved" && <span>含义待核</span>}
          </div>
          {!!d.alternatives?.length && (
            <nav className="alternative-words" aria-label="同形词条">
              <span>同一拼写也可查</span>
              {d.alternatives.map((word) => (
                <a
                  key={word.lemma_id}
                  href={entryHash(word.lemma_id, word.lemma)}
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
            en = translate(s, "en");
          return (
            <section
              className={s.sense_id === api.view.matchedId ? "sense is-matched" : "sense"}
              key={s.sense_id}
              id={"sense-" + s.sense_id}
            >
              <span className="sense-number">
                {String(i + 1).padStart(2, "0")}
              </span>
              <div className="min-w-0">
                {s.sense_id === api.view.matchedId ? (
                  <span className="sense-pos">
                    匹配义项{s.pos_label_zh ? " · " + s.pos_label_zh : ""}
                  </span>
                ) : s.pos_label_zh && pos.length > 1 && (
                  <span className="sense-pos">{s.pos_label_zh}</span>
                )}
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
        {!!d.forms?.items?.length && (
          <Extra title="词形">
            <div className="form-list">
              {d.forms.items.map((f, i) => (
                <span className="form-token" key={i}>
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
                <p key={i}>
                  <SourceLink url={s.url}>{s.name}</SourceLink>
                  {s.license && (
                    <>
                      {" "}
                      · <SourceLink url={s.license_url}>{s.license}</SourceLink>
                    </>
                  )}
                  {s.attribution && !s.attribution.includes("/Users/") && (
                    <> — {s.attribution}</>
                  )}
                </p>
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
                <WordLink key={item.lemma_id || i} item={item} api={api} />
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
