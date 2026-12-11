-- Saved model answers and search results. Mirrors backend/app/db.py.

create table if not exists llm_cache (
  key        varchar(64)  primary key,   -- SHA-256; never contains idea text
  provider   varchar(32)  not null,
  model      varchar(128) not null,
  task       varchar(32)  not null,
  tag        varchar(64),                -- idea fingerprint, so deleting an idea deletes its answers
  payload    jsonb        not null,
  created_at timestamptz  not null default now(),
  expires_at timestamptz  not null
);
create index if not exists ix_llm_cache_tag on llm_cache (tag);
create index if not exists ix_llm_cache_expires_at on llm_cache (expires_at);

create table if not exists search_cache (
  key          varchar(64) primary key,
  provider     varchar(32) not null,
  payload      jsonb       not null,
  retrieved_at timestamptz not null,
  expires_at   timestamptz not null
);
create index if not exists ix_search_cache_expires_at on search_cache (expires_at);

alter table llm_cache    enable row level security;
alter table search_cache enable row level security;
