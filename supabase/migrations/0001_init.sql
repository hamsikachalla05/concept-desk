-- Concept Desk schema for PostgreSQL / Supabase.
-- Mirrors backend/app/db.py. Apply with the Supabase SQL editor or `supabase db push`.

create table if not exists ideas (
  id               varchar(36) primary key,
  desk_id          varchar(64)  not null,
  title            varchar(120) not null,
  description      text         not null,
  problem          text,
  audience         text,
  solution         text,
  category         varchar(32)  not null default 'other',
  tech_preferences text,
  bookmarked       boolean      not null default false,
  created_at       timestamptz  not null default now()
);
create index if not exists ix_ideas_desk_id on ideas (desk_id);

create table if not exists analyses (
  id           varchar(36) primary key,
  idea_id      varchar(36) not null references ideas (id) on delete cascade,
  desk_id      varchar(64) not null,
  status       varchar(16) not null default 'queued'
               check (status in ('queued', 'running', 'completed', 'failed')),
  stage        varchar(32),
  mode         varchar(16),
  progress     jsonb       not null default '[]'::jsonb,
  report       jsonb,
  error        text,
  created_at   timestamptz not null default now(),
  completed_at timestamptz
);
create index if not exists ix_analyses_idea_id on analyses (idea_id);
create index if not exists ix_analyses_desk_id on analyses (desk_id, created_at desc);

-- The evidence registry: every retrieved source, per analysis.
create table if not exists sources (
  pk                serial primary key,
  analysis_id       varchar(36) not null references analyses (id) on delete cascade,
  source_id         varchar(16) not null,          -- S1, S2, ... as cited in the report
  type              varchar(16) not null,          -- web | github | paper
  provider          varchar(32) not null,          -- tavily | github | openalex | semantic_scholar
  title             text        not null,
  url               text        not null,
  retrieved_at      timestamptz not null,
  verification      varchar(16) not null,          -- verified | reachable | unreachable | unchecked | failed
  verification_note text,
  excerpt           text        not null default '',
  metadata          jsonb       not null default '{}'::jsonb,
  unique (analysis_id, source_id)
);
create index if not exists ix_sources_analysis_id on sources (analysis_id);

-- Every query sent to every provider, including failures and skips.
create table if not exists search_log (
  pk           serial primary key,
  analysis_id  varchar(36) not null references analyses (id) on delete cascade,
  provider     varchar(32) not null,
  query        text        not null,
  status       varchar(16) not null,               -- ok | failed | skipped
  result_count integer     not null default 0,
  error        text,
  duration_ms  integer     not null default 0
);
create index if not exists ix_search_log_analysis_id on search_log (analysis_id);

-- The API connects with the database owner role and scopes every query by desk_id.
-- Row level security blocks direct access through Supabase's public anon key.
alter table ideas      enable row level security;
alter table analyses   enable row level security;
alter table sources    enable row level security;
alter table search_log enable row level security;
