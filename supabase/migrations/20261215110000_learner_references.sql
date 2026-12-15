-- Entries absent from the graded project list have a reserved ID range.
-- Retain the foreign key for all original entries, including older releases.
set local lock_timeout = '4s';
alter table learner.words add column if not exists source_lemma_id bigint
    generated always as (case when lemma_id < 1000000000 then lemma_id end) stored
    references public.lemmas(id);
alter table learner.words drop constraint if exists words_lemma_id_fkey;

create table if not exists learner.citations (
  edition text not null,
  lemma_id bigint not null,
  title text not null check (btrim(title)<>''),
  url text not null check (url ~ '^https://[^[:space:]]+$'),
  sense_ids bigint[] not null default '{}',
  primary key (edition,lemma_id,url),
  foreign key (edition,lemma_id) references learner.words
);

-- de/het can differ across senses of the same noun.
create table if not exists learner.articles (
  edition text not null,
  sense_id bigint not null,
  article text not null check (article in ('de', 'het', 'de / het')),
  primary key (edition,sense_id),
  foreign key (edition,sense_id) references learner.meanings
);

-- Alternative spellings belong to a reading, not to an entire homograph.
create table if not exists learner.readings (
  edition text not null,
  sense_id bigint not null,
  spelling text not null check (btrim(spelling)<>'' and length(spelling)<=128),
  primary key (edition,sense_id),
  foreign key (edition,sense_id) references learner.meanings
);

-- Bind only unambiguous, individually checked inflections to a meaning.
-- The headword stays independent from the spelling of the form.
create table if not exists learner.form_senses (
  edition text not null,
  lemma_id bigint not null,
  spelling text not null check (btrim(spelling)<>'' and length(spelling)<=128),
  sense_id bigint not null,
  primary key (edition,lemma_id,spelling),
  foreign key (edition,lemma_id) references learner.words,
  foreign key (edition,sense_id) references learner.meanings
);

-- Collocations point into the usage notes of a specific meaning. They are
-- search keys only and must never appear among the inflections of the lemma.
create table if not exists learner.phrases (
  edition text not null,
  phrase text not null check (phrase=btrim(phrase) and length(phrase)<=128 and position(' ' in phrase)>0),
  sense_id bigint not null,
  primary key (edition,phrase),
  foreign key (edition,sense_id) references learner.meanings
);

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
    full join (select lemma_id from learner.words where edition=target and source_lemma_id is not null) w on l.id=w.lemma_id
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
    select 1 from learner.words w where w.edition=target and w.source_lemma_id is not null and not exists (
      select 1 from learner.meanings m where m.edition=w.edition and m.lemma_id=w.lemma_id
        and m.sense_id<1000000000)
  ) then raise exception 'No source for headword'; end if;
  if exists (
    select 1 from learner.words w left join public.lemmas l on l.id=w.lemma_id
    where w.edition=target and w.source_lemma_id is null and
      (l.id is not null or w.kind not in ('word','proper')
       or exists (select 1 from learner.redirects a where a.edition=w.edition and a.lemma_id=w.lemma_id)
       or not exists (select 1 from learner.citations c where c.edition=w.edition and c.lemma_id=w.lemma_id)
       or exists (select 1 from learner.meanings x where x.edition=w.edition and x.lemma_id=w.lemma_id
                   and x.sense_id<1000000000))
  ) then raise exception 'Invalid or unsourced supplemental headword'; end if;
  if exists (
    select 1 from learner.citations c cross join lateral unnest(c.sense_ids) ref(id)
    left join learner.meanings m on m.edition=c.edition and m.lemma_id=c.lemma_id and m.sense_id=ref.id
    where c.edition=target and m.sense_id is null
  ) then raise exception 'Citation points outside the entry'; end if;
  if exists (
    select 1 from learner.articles a join learner.meanings m using (edition,sense_id)
    where a.edition=target and m.pos<>'NOUN'
  ) then raise exception 'Article assigned to a non-noun'; end if;
  if exists (
    select 1 from learner.form_senses x
    join learner.meanings m using (edition,sense_id)
    join learner.words w on w.edition=x.edition and w.lemma_id=x.lemma_id
    where x.edition=target and (m.lemma_id<>x.lemma_id or x.spelling=w.spelling or w.kind='unresolved'
      or exists (select 1 from learner.readings r join learner.meanings n using (edition,sense_id)
        where r.edition=target and n.lemma_id=x.lemma_id and r.spelling=x.spelling)
      or not exists (
        select 1 from learner.forms v where v.edition=target and v.visible
          and v.lemma_id=x.lemma_id and v.spelling=x.spelling
        union all
        select 1 from learner.form_additions a where a.edition=target
          and a.lemma_id=x.lemma_id and a.spelling=x.spelling
      ))
  ) then raise exception 'Invalid sense-specific inflection'; end if;
  if exists (
    select 1 from learner.phrases p join learner.meanings m using (edition,sense_id)
    where p.edition=target and (m.text_hash is null
      or exists (select 1 from learner.words w where w.edition=target and lower(w.spelling)=lower(p.phrase)))
  ) then raise exception 'Invalid collocation'; end if;
  if exists (
    select 1 from learner.form_additions a join learner.forms v using (edition,lemma_id)
    where a.edition=target and a.spelling=v.spelling
  ) then raise exception 'Supplemental form duplicates existing spelling'; end if;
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
