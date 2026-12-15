-- Earlier editions keep their selection and ranking defaults. This migration
-- adds metadata to the learner edition only, leaving the source corpus intact.
set local lock_timeout = '4s';
alter table learner.readings add column if not exists auto_select boolean not null default true;
alter table learner.form_additions add column if not exists is_base boolean not null default false;
comment on column learner.readings.auto_select is
  'False for a displayed spelling whose other common uses make automatic sense selection misleading.';
comment on column learner.form_additions.is_base is
  'Reviewed base form, e.g. the uninflected aanstaand alongside headword aanstaande.';
