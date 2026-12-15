-- A synset id imported with a word is not proof of equivalence for every
-- meaning of that word. Keep a decision per source row, even for exclusions.
set local lock_timeout = '4s';
create table if not exists learner.relation_reviews (
  edition text not null references learner.editions,
  source text not null check (source in ('sense_relations','lemma_relations')),
  relation_id bigint not null,
  raw_from bigint not null,
  raw_to bigint not null,
  raw_type text not null,
  confidence numeric not null check (confidence between 0 and 1),
  from_sense_id bigint,
  to_sense_id bigint,
  relation_type text,
  reason text not null check (reason ~ '[一-龥]'),
  primary key (edition, source, relation_id),
  foreign key (edition,from_sense_id) references learner.meanings,
  foreign key (edition,to_sense_id) references learner.meanings,
  check (num_nonnulls(from_sense_id, to_sense_id, relation_type) in (0,3)),
  check (from_sense_id <> to_sense_id),
  check (relation_type in ('same_synset','related','family_head','family_member','collocation'))
);
create index if not exists reviewed_neighbours
  on learner.relation_reviews(edition,from_sense_id) where relation_type is not null;

-- The importer calls this in the transaction that writes an edition. A stale
-- corpus export, an omitted row, or a link to a different word must abort it.
create or replace function learner.check_relations(target text) returns void
language plpgsql set search_path=pg_catalog,public,pg_temp as $$
begin
  if not exists (select 1 from learner.editions where edition=target) then
    raise exception 'Unknown edition';
  end if;
  if exists (
    with raw as (
      select 'sense_relations'::text as source, r.id as relation_id, r.sense_id_from raw_from,
             r.sense_id_to raw_to, r.relation_type raw_type, r.confidence, f.lemma_id src, t.lemma_id dst
        from public.sense_relations r
        left join public.senses f on f.id=r.sense_id_from
        left join public.senses t on t.id=r.sense_id_to
      union all
      select 'lemma_relations', id, lemma_id_from, lemma_id_to, relation_type, confidence, lemma_id_from, lemma_id_to
        from public.lemma_relations
    ), reviewed as (
      select r.*, f.lemma_id src, t.lemma_id dst, f.text_hash src_hash, t.text_hash dst_hash
        from learner.relation_reviews r
        left join learner.meanings f on f.edition=r.edition and f.sense_id=r.from_sense_id
        left join learner.meanings t on t.edition=r.edition and t.sense_id=r.to_sense_id
        where r.edition=target
    )
    select 1 from raw a full join reviewed b using(source,relation_id)
    where a.relation_id is null or b.relation_id is null
       or (a.raw_from,a.raw_to,a.raw_type,a.confidence)
          is distinct from (b.raw_from,b.raw_to,b.raw_type,b.confidence)
       or (b.relation_type is not null and
           ((a.src,a.dst) is distinct from (b.src,b.dst) or b.src=b.dst
            or b.src_hash is null or b.dst_hash is null
            or b.relation_type not in (a.raw_type,'related')))
  ) then raise exception 'Incomplete, stale or misdirected relation review'; end if;
  if exists (
    select 1 from learner.relation_reviews r
    where r.edition=target and r.source='sense_relations' and r.relation_type is not null
      and not exists (
        select 1 from learner.relation_reviews t
        where t.edition=target and t.source=r.source and t.relation_type=r.relation_type
          and t.from_sense_id=r.to_sense_id and t.to_sense_id=r.from_sense_id
      )
  ) then raise exception 'Missing reciprocal sense relation'; end if;
end $$;
revoke execute on function learner.check_relations(text) from public;
do $$ begin
  if exists (select 1 from pg_roles where rolname='search_service_user') then
    grant select on learner.relation_reviews to search_service_user;
  end if;
end $$;
