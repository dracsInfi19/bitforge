-- BitForge feedback table. Run once in Supabase: SQL Editor > New query > paste > Run.
-- The app inserts with the publishable (anon) key. Only INSERT is allowed for that key, so nothing can be read back through it.
-- Read the feedback in the Supabase dashboard: Table Editor > feedback.

create table if not exists public.feedback (
  id          bigint generated always as identity primary key,
  created_at  timestamptz not null default now(),
  name        text,
  email       text,
  role        text,
  category    text not null,
  rating      smallint check (rating between 1 and 5),
  message     text check (char_length(message) <= 2000),
  page        text
);

alter table public.feedback enable row level security;

drop policy if exists "app can insert feedback" on public.feedback;
create policy "app can insert feedback" on public.feedback
  for insert to anon, authenticated with check (true);
