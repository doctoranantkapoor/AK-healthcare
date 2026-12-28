-- Change a family member's details (owner 2026-12-28): when a family member's name is changed, their vaccine
-- records (vaccinations.person holds the name) move to the new name. Patients could only insert and delete vaccine
-- rows; now they may also update `person`. The existing policy "vaccines: own" (for all, user_id = auth.uid() in
-- using and with check) keeps this to the patient's own rows, and no other column can be changed.
grant update (person) on public.vaccinations to authenticated;
