-- Every minute, ask the website to send video-call reminders (10 minutes before and at the booked time).
-- The real CRON_SECRET (also set as a Vercel environment variable) is used in the database; it is
-- redacted here because this repo is public.
create extension if not exists pg_cron;
create extension if not exists pg_net with schema extensions;
select cron.unschedule(jobid) from cron.job where jobname = 'ak-call-reminders';
select cron.schedule('ak-call-reminders', '* * * * *',
  $$ select net.http_get(url := 'https://akhealthcare.site/api/cron/reminders',
       headers := jsonb_build_object('x-cron-key', '<CRON_SECRET>'), timeout_milliseconds := 20000) $$);
