# Native name and parameter audit

The report `native-audit-scarlett-1.0.2.1.tsv` was generated from the Native constants currently declared under `src/`.
It joins the public `data/natives/natives.tsv` table with the project's extracted Scarlett handler table.

Run it again after updating either source table with the following command.

```powershell
python tools/audit_natives.py `
  --database C:\path\gta6-hash-database-main `
  --output analysis/native-audit-scarlett-1.0.2.1.tsv
```

The audit found 154 Native constants.

| Result | Count |
| --- | ---: |
| Parameter or return signature available | 37 |
| Name available without a signature | 114 |
| No usable name or signature | 3 |
| Missing from both tables | 0 |

The local Scarlett table classifies the constants as 13 confirmed, 19 likely, 12 guess, 109 unnamed, and 1 `not_in_native_db`.
The three unnamed constants are `kFirstPersonCameraMode`, `kSetVehicleBurnout`, and `kSetGravityLevel`.
Their project symbols describe their intended use, but the audit does not infer a public Native name or parameter list for them.

Database names and local Scarlett names are shown in separate columns because a public name does not by itself verify the target image's behavior.
The `database_ps5_handler` column is retained for provenance and is not treated as an Xbox or VIctory RVA.
