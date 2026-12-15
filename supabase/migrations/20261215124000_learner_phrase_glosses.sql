-- Reviewed translations of complete collocations. These are not translations
-- of the headword in isolation. Existing editions may have no collocations.
set local lock_timeout = '4s';
create table if not exists learner.phrase_glosses (
  edition text not null,
  phrase text not null,
  zh text not null check (btrim(zh)<>'' and zh ~ '[一-龥]'),
  en text not null check (btrim(en)<>'' and en !~ '[一-龥]'),
  equivalents_nl text check (equivalents_nl !~ '[一-龥]'),
  primary key (edition, phrase),
  foreign key (edition, phrase) references learner.phrases
);
do $$ begin
  if exists (select 1 from pg_roles where rolname='search_service_user') then
    grant select on learner.phrase_glosses to search_service_user;
  end if;
end $$;
