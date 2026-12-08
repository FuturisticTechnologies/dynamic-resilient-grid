# Runbook: rotating the storage account key (drgdata file share)

The Container Apps Azure Files mount authenticates with a storage account key.
That key is read from the account at deploy time and passed to Bicep as a
secure parameter. It is never written to a deployment output or to the repo.

Rotate it on a schedule (at least every 90 days) and after any suspected leak.
Rotate the two keys one at a time, so the mount keeps working throughout.

## Procedure

Replace `<account>` with the storage account (`st...` in `rg-drg-<env>`) and
`<rg>` with the resource group.

1. **Renew the secondary key** (not in use yet):

   ```bash
   az storage account keys renew -g <rg> -n <account> --key secondary
   ```

2. **Point the template at the secondary key.** In `infra/azure/main.bicep`,
   change `storageRef.listKeys().keys[0].value` to `keys[1]`. Then redeploy:

   ```bash
   az deployment group create -g <rg> -f infra/azure/main.bicep \
     -p infra/azure/main.parameters.json
   ```

   The Container Apps environment storage is updated in place. The apps keep
   serving while it changes.

3. **Renew the primary key** (no longer in use):

   ```bash
   az storage account keys renew -g <rg> -n <account> --key primary
   ```

4. **Point the template back at the primary key** (`keys[0]`) and redeploy as
   in step 2.

5. **Check the mount.** Confirm the API and dashboard still read the data share,
   for example by loading the dashboard forecast page. Confirm the nightly job
   (`cj-drg-pipeline`) runs cleanly on its next schedule.

## Things to avoid

- Do not put the key in a workflow, a `.env` file, or the repo.
- Do not add the key to a Bicep `output`. The template has no such output, and
  `az deployment` logs would expose it.
- Do not renew both keys in a row. The mount breaks until the redeploy in step 2
  or step 4 lands.
