-- Keep corpus evidence, earlier editions and editorial decisions independent.
-- A release can be loaded and checked while the search process uses its pinned edition.
create schema if not exists learner;
revoke all on schema learner from public;

create table if not exists learner.editions (
  edition text primary key check (edition ~ '^[a-z0-9.-]{1,64}$'),
  source_sha256 text not null check (source_sha256 ~ '^[a-f0-9]{64}$'),
  embedding_model text not null,
  index_version text not null check (index_version not like 'stale:%'),
  created_at timestamptz not null default now(),
  active boolean not null default false
);
create unique index if not exists learner_one_active on learner.editions (active) where active;

create table if not exists learner.words (
  edition text not null references learner.editions,
  lemma_id bigint not null references public.lemmas,
  spelling text not null check (btrim(spelling) <> ''),
  kind text not null check (kind in ('word','proper','abbreviation','symbol','unresolved')),
  primary key (edition, lemma_id)
);

create table if not exists learner.meanings (
  edition text not null,
  lemma_id bigint not null,
  -- Newly authored senses have no corpus parent; activation checks the ID ranges.
  sense_id bigint not null,
  ordinal smallint not null check (ordinal > 0),
  pos text not null references public.pos_tags(tag),
  definition_nl text not null check (btrim(definition_nl) <> ''),
  zh text not null check (zh ~ '[一-龥]'),
  en text not null check (btrim(en) <> '' and en !~ '[一-龥]'),
  note_zh text check (note_zh ~ '[一-龥]'),
  examples jsonb not null check (jsonb_typeof(examples)='array' and jsonb_array_length(examples)>0),
  text_hash text check (text_hash ~ '^[a-f0-9]{64}$'),
  primary key (edition, sense_id),
  foreign key (edition, lemma_id) references learner.words,
  unique (edition, lemma_id, ordinal),
  unique (edition, lemma_id, zh)
);
alter table learner.meanings drop constraint if exists meanings_sense_id_fkey;
create index if not exists learner_semantic_key on learner.meanings (edition, text_hash);

-- An erroneous headword remains addressable, including old example links.
create table if not exists learner.redirects (
  edition text not null,
  lemma_id bigint not null,
  target_id bigint not null,
  target_sense_id bigint not null,
  primary key (edition, lemma_id),
  check (lemma_id <> target_id),
  foreign key (edition, lemma_id) references learner.words,
  foreign key (edition, target_id) references learner.words,
  foreign key (edition, target_sense_id) references learner.meanings
);

-- One decision per live source sense. Null target means withheld with a reason.
create table if not exists learner.decisions (
  edition text not null references learner.editions,
  source_sense_id bigint not null references public.senses,
  sense_id bigint,
  batch text not null,
  reason text,
  primary key (edition, source_sense_id),
  foreign key (edition, sense_id) references learner.meanings,
  check ((sense_id is null and nullif(btrim(reason),'') is not null) or sense_id is not null)
);
create index if not exists learner_decision_target on learner.decisions (edition, sense_id);

-- Search can recognize inflections without recommending every corpus spelling.
create table if not exists learner.forms (
  edition text not null,
  lemma_id bigint not null,
  form_id bigint not null references public.forms,
  spelling text not null check (btrim(spelling)<>''),
  visible boolean not null,
  primary key (edition, form_id),
  foreign key (edition, lemma_id) references learner.words,
  unique (edition, lemma_id, spelling)
);
alter table learner.forms add column if not exists label_zh text check (label_zh ~ '[一-龥]');

-- Genuine missing spellings and separated variants have no public.forms row.
create table if not exists learner.form_additions (
  edition text not null,
  lemma_id bigint not null,
  spelling text not null check (btrim(spelling)<>''),
  label_zh text not null check (label_zh ~ '[一-龥]'),
  primary key (edition,lemma_id,spelling),
  foreign key (edition,lemma_id) references learner.words
);

-- Keep the original sentence, attribution and foreign keys. Only an explicitly
-- selected sentence with a translation can be published as a corpus example.
create table if not exists learner.corpus (
  edition text not null,
  lemma_id bigint not null,
  example_id bigint not null references public.lemma_examples,
  zh text not null check (zh ~ '[一-龥]'),
  primary key (edition, example_id),
  foreign key (edition, lemma_id) references learner.words
);
create index if not exists learner_corpus_lemma on learner.corpus(edition, lemma_id);

create table if not exists learner.expressions (
  edition text not null,
  lemma_id bigint not null,
  expression_id bigint not null references public.lexical_expressions,
  expression_nl text not null check (btrim(expression_nl) <> ''),
  zh text not null check (zh ~ '[一-龥]'),
  en text not null check (btrim(en) <> '' and en !~ '[一-龥]'),
  definition_nl text not null check (btrim(definition_nl) <> ''),
  example_nl text not null check (btrim(example_nl) <> '' and example_nl !~ '[一-龥]'),
  example_zh text not null check (example_zh ~ '[一-龥]'),
  primary key (edition, expression_id),
  foreign key (edition, lemma_id) references learner.words
);

-- Reuse vectors only for byte-identical model inputs, including across revisions.
create table if not exists learner.vectors (
  embedding_model text not null,
  text_hash text not null check (text_hash ~ '^[a-f0-9]{64}$'),
  embedding extensions.vector(1024) not null,
  primary key (embedding_model, text_hash)
);
create index if not exists learner_vector_cosine on learner.vectors
  using hnsw (embedding extensions.vector_cosine_ops);

-- Refuse partial editions, stale source IDs, cross-lemma merges or missing vectors.
create or replace function learner.activate(target text) returns void
language plpgsql set search_path=pg_catalog,public,pg_temp as $$
declare
  selected learner.editions%rowtype;
begin
  lock table learner.editions in share row exclusive mode;
  select * into strict selected from learner.editions where edition=target;
  if exists (
    select 1 from (select id from public.lemmas where review_status='accepted') l
    full join (select lemma_id from learner.words where edition=target) w on l.id=w.lemma_id
    where l.id is null or w.lemma_id is null
  ) or not exists (select 1 from learner.words where edition=target) then
    raise exception 'Incomplete headword coverage';
  end if;
  if exists (
    select 1 from (
      select s.id from public.senses s join public.lemmas l on l.id=s.lemma_id
      where l.review_status='accepted' and s.review_status<>'rejected' and s.merged_into_sense_id is null
    ) s full join (select source_sense_id from learner.decisions where edition=target) d
      on s.id=d.source_sense_id where s.id is null or d.source_sense_id is null
  ) then raise exception 'Incomplete or stale source coverage'; end if;
  if exists (
    select 1 from learner.decisions d join public.senses s on d.source_sense_id=s.id
    join learner.meanings m using (edition, sense_id)
    where d.edition=target and (s.lemma_id<>m.lemma_id or m.sense_id>=1000000000)
  ) or exists (
    select 1 from learner.forms f join public.forms p on p.id=f.form_id
    where f.edition=target and (f.lemma_id<>p.lemma_id or not p.is_active)
  ) or exists (
    select 1 from learner.corpus c join public.lemma_examples a on a.id=c.example_id
    where c.edition=target and (c.lemma_id<>a.lemma_id or not a.is_active)
  ) or exists (
    select 1 from learner.expressions x join public.lexical_expressions e on e.id=x.expression_id
    left join learner.decisions d on d.edition=x.edition and e.sense_id=d.source_sense_id
    where x.edition=target and (e.lemma_id<>x.lemma_id or e.review_status='rejected'
      or d.sense_id is null)
  ) then raise exception 'Cross-lemma or invalid links'; end if;
  if exists (
    select 1 from learner.corpus c join public.lemma_examples a on a.id=c.example_id
    where c.edition=target group by c.lemma_id,lower(btrim(a.ex_nl)) having count(*)>1
  ) then raise exception 'Duplicate corpus example'; end if;
  if exists (
    select 1 from learner.words w left join learner.redirects a using (edition,lemma_id)
    where w.edition=target and a.lemma_id is null group by w.spelling having count(*)>1
  ) then raise exception 'Duplicate canonical spelling'; end if;
  if exists (
    select 1 from learner.redirects a
    join learner.meanings m on m.edition=a.edition and m.sense_id=a.target_sense_id
    join learner.words w on w.edition=a.edition and w.lemma_id=a.target_id
    where a.edition=target and (m.lemma_id<>a.target_id or w.kind='unresolved' or
      exists (select 1 from learner.redirects b where b.edition=a.edition and b.lemma_id=a.target_id)
      or (select count(*) from learner.meanings x where x.edition=a.edition and x.lemma_id=a.lemma_id)<>1)
  ) then raise exception 'Invalid headword redirect'; end if;
  if exists (
    select 1 from learner.words w where w.edition=target and not exists (
      select 1 from learner.meanings m where m.edition=w.edition and m.lemma_id=w.lemma_id
        and m.sense_id<1000000000)
  ) then raise exception 'No source for headword'; end if;
  if exists (
    select 1 from learner.words w left join learner.meanings m using (edition,lemma_id)
    left join learner.redirects a on a.edition=w.edition and a.lemma_id=w.lemma_id
    left join learner.decisions d on d.edition=m.edition and d.source_sense_id=m.sense_id
    left join public.senses s on s.id=m.sense_id
    left join learner.vectors v on v.text_hash=m.text_hash and v.embedding_model=selected.embedding_model
    where w.edition=target and (m.sense_id is null
      or (m.sense_id<1000000000 and d.sense_id is distinct from m.sense_id)
      or (m.sense_id>=1000000000 and s.id is not null)
      or (w.kind<>'unresolved' and a.lemma_id is null and v.text_hash is null)
      or ((w.kind='unresolved' or a.lemma_id is not null) and m.text_hash is not null))
  ) then raise exception 'Missing canonical decision, meaning or embedding'; end if;
  if exists (
    select 1 from learner.meanings m cross join lateral jsonb_array_elements(m.examples) e
    where m.edition=target and (nullif(btrim(e->>'nl'),'') is null
      or coalesce(e->>'zh','') !~ '[一-龥]' or e->>'nl' ~ '[一-龥]')
  ) then raise exception 'Invalid bilingual example'; end if;
  update learner.editions set active=false where active;
  update learner.editions set active=true where edition=target;
end $$;
revoke execute on function learner.activate(text) from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname='search_service_user') then
    grant usage on schema learner to search_service_user;
    grant select on all tables in schema learner to search_service_user;
  end if;
end $$;
