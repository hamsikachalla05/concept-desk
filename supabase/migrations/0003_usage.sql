-- Daily counters for the public limits (backend/app/limits.py).
create table if not exists usage (
    key varchar(96) primary key,
    count integer not null default 0
);
alter table usage enable row level security;
