# Skyward 0.6.1 OTA4 · Marble 111 · 4.0.2.0 diagnostic build

For POCO F5 / Redmi Note 12 Turbo with matching Marble 111 Nova or Rootless modules only. Each 96 MiB image is a **kernel-less recovery partition image**. No device tests. Uses a new test signing key, which does not match the recovery key in installed vbmeta. Do not flash to a verified slot or assume fastboot boot works. Do not relock. No partition writing or AVB changes are part of the build.
 
Data opening is read-only. This is not a full write blocker. Do not use install, reset, repair or wipe. The test only checks whether Skyward can list existing files after normal authentication. Return only the M402 message or screenshot. Never share keys, credentials or metadata contents.

Source under AGPL-3.0-or-later [AMD178B/skyward](https://github.com/AMD178B/skyward/tree/543f4144e6c1c372a0842a655526798d8ff36054) plus skyward-402.patch. Build with the matching repository workflow .github/workflows/sky402.yml. Base ramdisks and drivers from marble-111.
