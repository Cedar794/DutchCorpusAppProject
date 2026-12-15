-- Reviewed alternative translations for reverse lookup. Keep the public
-- translation concise, and keep aliases scoped to a single edition.
set local lock_timeout = '4s';
create table if not exists learner.phrase_aliases (
  edition text not null,
  phrase text not null,
  alias text not null check (char_length(btrim(alias)) between 1 and 512 and alias !~ '[;；]'),
  primary key (edition, phrase, alias),
  foreign key (edition, phrase) references learner.phrase_glosses
);
do $$ begin
  if exists (select 1 from pg_roles where rolname='search_service_user') then
    grant select on learner.phrase_aliases to search_service_user;
  end if;
end $$;
