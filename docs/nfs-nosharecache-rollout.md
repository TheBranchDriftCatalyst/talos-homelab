# NFS orphan cleanup + nosharecache rollout

Generated 2026-12-29 from live cluster state.

## Summary

| | count |
|---|---:|
| NFS PVs total | 125 |
| **Released (orphaned) — deletion candidates** | **43** |
| of which postgres fossils | 28 |
| Bound on fatboy-nfs-appdata (rollout scope) | 53 |

## READ THIS BEFORE DELETING

Every one of these is `persistentVolumeReclaimPolicy: Retain`. **Deleting the PV
object does NOT delete the data on the NAS.** That is deliberate and it means:

- Deleting the PV objects is **safe and reversible** — a new PV pointing at the
  same `nfs.path` re-exposes the data.
- It does **NOT reclaim any Synology space.** Freeing space is a SEPARATE,
  genuinely destructive decision about the directories under
  `/volume1/appdata/...`, and nothing here does that.

So: delete the objects freely; treat the NAS directories as a second question.

## A. Postgres fossils (28) — from the move off NFS onto local-path

These are replicas of CNPG clusters that now live on local NVMe. Postgres should
never have been on NFS; these are the leftovers.

| PV | former claim | capacity | path |
|---|---|---:|---|
| `pvc-cb01b826-0027-47a6-a0c2-a86e5a1c4674` | authentik/authentik-postgres-1 | 8Gi | `/volume1/appdata/authentik/authentik-postgres-1` |
| `pvc-8e5545c6-c687-4f5b-b646-a193c62d3ba1` | authentik/authentik-postgres-2 | 8Gi | `/volume1/appdata/authentik/authentik-postgres-2` |
| `pvc-6b33794d-a9b5-411c-aed0-677a2d5e9394` | authentik/authentik-postgres-3 | 8Gi | `/volume1/appdata/authentik/authentik-postgres-3` |
| `pvc-99925b95-0d28-4ace-8467-fda5758ab217` | boomtime/boomtime-postgres-1 | 10Gi | `/volume1/appdata/boomtime/boomtime-postgres-1` |
| `pvc-3902c9cc-7f60-438a-b659-e4f422f9ee13` | boomtime/boomtime-postgres-2 | 10Gi | `/volume1/appdata/boomtime/boomtime-postgres-2` |
| `pvc-880e5723-c825-4018-9c60-40cf5add15e8` | boomtime/boomtime-postgres-3 | 10Gi | `/volume1/appdata/boomtime/boomtime-postgres-3` |
| `pvc-9aae628f-6549-4d07-80b4-378a966420fc` | catalyst-data/dagster-postgres-1 | 10Gi | `/volume1/appdata/catalyst-data/dagster-postgres-1` |
| `pvc-8ccb71d3-f995-408e-949f-7fd84e6d93ee` | catalyst-data/postgres-knowledge-1 | 5Gi | `/volume1/appdata/catalyst-data/postgres-knowledge-1` |
| `pvc-4bb5703a-3c7a-4deb-a0d2-31a6f698369b` | crowdsec/crowdsec-postgres-2 | 5Gi | `/volume1/appdata/crowdsec/crowdsec-postgres-2` |
| `pvc-2758f48e-b0ee-4a12-9874-92eaa29393ac` | crowdsec/crowdsec-postgres-3 | 5Gi | `/volume1/appdata/crowdsec/crowdsec-postgres-3` |
| `pvc-36a455ac-4ff4-42f6-b2b5-90a563448031` | crowdsec/crowdsec-postgres-4 | 5Gi | `/volume1/appdata/crowdsec/crowdsec-postgres-4` |
| `pvc-d66fdbd4-e9f3-408f-867c-4b28c6454d66` | forgejo/forgejo-postgres-2 | 10Gi | `/volume1/appdata/forgejo/forgejo-postgres-2` |
| `pvc-0fbde55a-d845-4e89-9856-f4f2db68eebf` | forgejo/forgejo-postgres-3 | 10Gi | `/volume1/appdata/forgejo/forgejo-postgres-3` |
| `pvc-44744ac6-3c9a-424d-86c9-e94fde916529` | forgejo/forgejo-postgres-4 | 10Gi | `/volume1/appdata/forgejo/forgejo-postgres-4` |
| `pvc-3ea372f8-7ff6-480e-8957-14978348a1f5` | home-automation/homeassistant-postgres-1 | 2Gi | `/volume1/appdata/home-automation/homeassistant-postgres-1` |
| `pvc-3eda1f98-def0-4e52-bff2-9642d5aa6b50` | home-automation/homeassistant-postgres-2 | 2Gi | `/volume1/appdata/home-automation/homeassistant-postgres-2` |
| `pvc-c4a20323-be6f-43f1-bb77-6de2ef45f105` | home-automation/homeassistant-postgres-3 | 2Gi | `/volume1/appdata/home-automation/homeassistant-postgres-3` |
| `pvc-69beced1-3d4d-4bb8-a7a3-557e8cc424ba` | home-automation/linkwarden-postgres-1 | 5Gi | `/volume1/appdata/home-automation/linkwarden-postgres-1` |
| `pvc-b733fbf0-1f71-49d4-800c-60d34daa9632` | media-experimental/bookorbit-postgres-1 | 10Gi | `/volume1/appdata/media-experimental/bookorbit-postgres-1` |
| `pvc-ec9ca42d-36df-4cd4-80ca-5d7a55442b3e` | media-experimental/bookorbit-postgres-1 | 10Gi | `/volume1/appdata/media-experimental/bookorbit-postgres-1` |
| `pvc-62ae5bb0-bce6-4759-a03d-5d92c1212d0c` | media-private/immich-postgres | 5Gi | `/volume1/appdata/media-private/immich-postgres` |
| `pvc-89c0cf5d-7cd4-4455-a45f-ac649d3a2e39` | media-private/zipline-postgres | 1Gi | `/volume1/appdata/media-private/zipline-postgres` |
| `pvc-97c65604-ba5f-48d2-a371-452e941e4ec8` | media-private/zipline-postgres-1 | 2Gi | `/volume1/appdata/media-private/zipline-postgres-1` |
| `pvc-88ada701-0beb-4440-a784-904cd8e1c36e` | media/arr-postgres-1 | 20Gi | `/volume1/appdata/media/arr-postgres-1` |
| `pvc-23ec213a-372e-4149-8053-85dd08ab6c22` | media/arr-postgres-2 | 20Gi | `/volume1/appdata/media/arr-postgres-2` |
| `pvc-3eae84ed-58af-4e6d-bd20-6850801d3dd7` | media/arr-postgres-3 | 20Gi | `/volume1/appdata/media/arr-postgres-3` |
| `pvc-2b904306-b207-43a1-9d32-938d7d81f9b6` | openscad/manyfold-postgres-2 | 10Gi | `/volume1/appdata/openscad/manyfold-postgres-2` |
| `pvc-9cd3ac81-d9b7-44de-bb53-7e7a9a46a1a1` | openscad/manyfold-postgres-3 | 10Gi | `/volume1/appdata/openscad/manyfold-postgres-3` |

## B. Other orphans (15)

| PV | former claim | capacity | path |
|---|---|---:|---|
| `pvc-c8a488fd-19a9-4628-9617-b38c8369a5d5` | cnpg-poc/poctest-1 | 1Gi | `/volume1/appdata/cnpg-poc/poctest-1` |
| `pvc-c1df485a-5e2e-49f0-b0cc-386e15c97d9c` | cnpg-poc2/poc2-1 | 1Gi | `/volume1/appdata/cnpg-poc2/poc2-1` |
| `pvc-972100b3-f0fd-4a3e-9756-d8398f42e3ce` | crossplane-demo/plausible-db-2 | 2Gi | `/volume1/appdata/crossplane-demo/plausible-db-2` |
| `pvc-35b16b0e-c9c5-4c08-8ad6-6b086aab1742` | crossplane-demo/plausible-db-3 | 2Gi | `/volume1/appdata/crossplane-demo/plausible-db-3` |
| `pvc-f9ee5db4-613d-4fc4-8e8e-937a41062450` | crossplane-demo/plausible-db-4 | 2Gi | `/volume1/appdata/crossplane-demo/plausible-db-4` |
| `pvc-6c795dfd-a88a-4733-9053-5b368ad8998f` | media-experimental/bookorbit-data | 20Gi | `/volume1/appdata/media-experimental/bookorbit-data` |
| `pvc-f78ecfad-5ff9-4100-926c-2a09403b093a` | media-private/immich-ml-cache | 10Gi | `/volume1/appdata/media-private/immich-ml-cache` |
| `pvc-790c5e0b-b2c0-4211-b288-0b8af4c9a319` | media-private/immich-uploads | 100Gi | `/volume1/appdata/media-private/immich-uploads` |
| `pvc-0e7a30d6-e447-4fce-8049-296503a09bbc` | media-private/zipline-uploads | 10Gi | `/volume1/appdata/media-private/zipline-uploads` |
| `pvc-2d85be86-88f0-45be-abac-fc6677bbd5f3` | scratch/cdi-smoke-test | 284058684 | `/volume1/appdata/scratch/cdi-smoke-test` |
| `pvc-4b896da5-f631-4d54-b90b-4910751991bf` | tor-onion/onion-smoke-data | 1Mi | `/volume1/appdata/tor-onion/onion-smoke-data` |
| `pvc-87a5482d-96a8-4eef-b63a-aac32449f8af` | tor-onion/onion-smoke-data | 1Mi | `/volume1/appdata/tor-onion/onion-smoke-data` |
| `pvc-f3d8e97c-9345-41e7-97ca-bbfde447ae2f` | tor-onion/onion-smoke-data | 1Mi | `/volume1/appdata/tor-onion/onion-smoke-data` |
| `pvc-3f2409ca-b003-4eda-b2c4-95ed76ecc332` | vpn-gateway/secure-chrome-data | 5Gi | `/volume1/appdata/vpn-gateway/secure-chrome-data` |
| `pvc-1172cc6b-79c8-4dd2-8c4c-d21d2d890950` | vpn/ahmia-onion-data | 128Mi | `/volume1/appdata/vpn/ahmia-onion-data` |

## Deletion command

Objects only — data stays on the NAS:

```sh
kubectl delete pv $(kubectl get pv -o json \
  | jq -r '.items[] | select(.spec.nfs) | select(.status.phase=="Released") | .metadata.name' \
  | tr '\n' ' ')
```

Verify first with the same selector and `--dry-run=client`.

## Batched rollout — converting existing volumes

The StorageClass change (`a626165a`) covers NEW PVs. The backfill CronJob
(`f55a1597`) appends `nosharecache` to existing Bound PVs on the class.

**Patching a PV does not remount it.** The option takes effect only when the
volume is next mounted, so the backfill changes nothing about a running
workload. Converting a volume means restarting its consumer.

### Order of operations

1. Let the backfill CronJob run (or trigger it once) and confirm its summary
   line: `patched=N already=M failed=0`. It **exits 1 on an empty selector** —
   a silent zero would be indistinguishable from "already done".
2. Restart consumers **in batches of ~10**, lowest-risk first:
   - logs/cache volumes (`kometa-config-nfs`, `*-logs`, `*-cache`)
   - media config (`sonarr-config`, `radarr-config`, `tdarr-*`)
   - leave anything with a database last
3. After each batch, confirm the converted mounts report **distinct** counters:
   `node_mountstats_nfs_total_write_bytes_total` should gain distinct values
   rather than collapsing onto a shared one.

### Do NOT convert these two without thinking

`nosharecache` gives each mount its own attribute cache, which only matters
where the SAME directory is mounted twice. On this class exactly two are
genuinely double-mounted:

| path | claimed from |
|---|---|
| `/volume1/appdata/downloads/metube-downloads` | `catalyst-data/` and `downloads/` |
| `/volume1/appdata/downloads/tubesync-downloads` | `catalyst-data/` and `downloads/` |

Both are download staging directories, not databases, so the risk is a stale
attribute read between the two consumers rather than corruption. The other 13
shared paths are one Bound + one Released PV and are not concurrently mounted.

### Measured cost

10 extra superblocks on talos06 moved Slab by **-784 kB** and SUnreclaim by
**-96 kB** — both negative, i.e. below the measurement floor on a node carrying
4.8 GB of slab while MemAvailable drifted +151 MB on its own. Honest bound:
under ~15 MB per superblock and almost certainly far less. It does **not**
multiply TCP connections; transport is shared per server+version.
