# Changelog

<!-- version list -->

## v1.1.1 (2026-12-23)

### Chores

- **deps**: Lock file maintenance
  ([#87](https://github.com/breww-oss/django-deferred-migrations/pull/87),
  [`ff751f2`](https://github.com/breww-oss/django-deferred-migrations/commit/ff751f28ebf3029adc5fea6c110cc5632db30032))

- **deps**: Lock file maintenance
  ([#81](https://github.com/breww-oss/django-deferred-migrations/pull/81),
  [`4c9ffd0`](https://github.com/breww-oss/django-deferred-migrations/commit/4c9ffd0cac704fa57b3be5ee62f4518909611e23))

- **deps**: Update ruff to v0.17.7
  ([#85](https://github.com/breww-oss/django-deferred-migrations/pull/85),
  [`a216205`](https://github.com/breww-oss/django-deferred-migrations/commit/a216205f7c068889c1b8dac0c2776ec9e061b6c1))

- **deps**: Update uv to v0.13.13
  ([#82](https://github.com/breww-oss/django-deferred-migrations/pull/82),
  [`55401c4`](https://github.com/breww-oss/django-deferred-migrations/commit/55401c4fc8a6ef44a033842ae82c7b894310fa46))

- **deps**: Update uv to v0.13.15
  ([#86](https://github.com/breww-oss/django-deferred-migrations/pull/86),
  [`490c9cf`](https://github.com/breww-oss/django-deferred-migrations/commit/490c9cf4f86dcefab31570a0d9a984c47ed6cc9e))

### Continuous Integration

- Build and publish the documentation
  ([#89](https://github.com/breww-oss/django-deferred-migrations/pull/89),
  [`a0d00d2`](https://github.com/breww-oss/django-deferred-migrations/commit/a0d00d28bcf1c31960b7df3b500918dc320676b7))

- **deps**: Update github actions
  ([#83](https://github.com/breww-oss/django-deferred-migrations/pull/83),
  [`45d4fd6`](https://github.com/breww-oss/django-deferred-migrations/commit/45d4fd60705681478fbb5dc3b05eb2901959269d))

- **deps**: Update github/codeql-action action to v4.39.6
  ([#84](https://github.com/breww-oss/django-deferred-migrations/pull/84),
  [`8e39a16`](https://github.com/breww-oss/django-deferred-migrations/commit/8e39a160b4fcb27d1c79c05207803a176236c832))

- **deps**: Update github/codeql-action action to v4.39.7
  ([#88](https://github.com/breww-oss/django-deferred-migrations/pull/88),
  [`d20733a`](https://github.com/breww-oss/django-deferred-migrations/commit/d20733abd4b166aad9e7f7bfcbf20ed03cad641d))

### Documentation

- Move the documentation to a Zensical site
  ([#89](https://github.com/breww-oss/django-deferred-migrations/pull/89),
  [`a0d00d2`](https://github.com/breww-oss/django-deferred-migrations/commit/a0d00d28bcf1c31960b7df3b500918dc320676b7))


## v1.1.0 (2026-12-03)

### Bug Fixes

- Address CodeRabbit review of the foreign key drop changes
  ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))

- Address CodeRabbit's third review of the foreign key drop changes
  ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))

- Decide swapped models the way Django does
  ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))

- Don't count operations on tableless models as DDL for E107
  ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))

- Match constraint removals by kind and refuse a direct RemoveConstraint import
  ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))

- Stop E107 changing a CreateModel's options, and correct the revert advice
  ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))

- Stop foreign key drops deadlocking pre-deploy migrations
  ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))

- Tidy foreign key drop helpers and correct their docs after review
  ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))

- Tighten foreign key drop placement after review
  ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))

### Chores

- **deps**: Lock file maintenance
  ([#72](https://github.com/breww-oss/django-deferred-migrations/pull/72),
  [`0580b27`](https://github.com/breww-oss/django-deferred-migrations/commit/0580b272bfed63d5ee0c837c6e46d5569d2c3c0d))

- **deps**: Lock file maintenance
  ([#69](https://github.com/breww-oss/django-deferred-migrations/pull/69),
  [`18617d5`](https://github.com/breww-oss/django-deferred-migrations/commit/18617d5214cbde348bc730bf420f6f7087bb1609))

- **deps**: Lock file maintenance
  ([#63](https://github.com/breww-oss/django-deferred-migrations/pull/63),
  [`3506736`](https://github.com/breww-oss/django-deferred-migrations/commit/350673673b6136ec3f5fa57bb90f70846991ff7c))

- **deps**: Lock file maintenance
  ([#59](https://github.com/breww-oss/django-deferred-migrations/pull/59),
  [`56ff60f`](https://github.com/breww-oss/django-deferred-migrations/commit/56ff60f17262e84bb58e85ef92c9d8b3119054fa))

- **deps**: Lock file maintenance
  ([#51](https://github.com/breww-oss/django-deferred-migrations/pull/51),
  [`bc149d0`](https://github.com/breww-oss/django-deferred-migrations/commit/bc149d0fa711bc0983a794f15b67f5245f41914c))

- **deps**: Lock file maintenance
  ([#34](https://github.com/breww-oss/django-deferred-migrations/pull/34),
  [`6767e36`](https://github.com/breww-oss/django-deferred-migrations/commit/6767e3673f0c779604391d7c6ab53332cb01f76e))

- **deps**: Lock file maintenance
  ([#26](https://github.com/breww-oss/django-deferred-migrations/pull/26),
  [`1a9d1a4`](https://github.com/breww-oss/django-deferred-migrations/commit/1a9d1a4d2242fc0a2f5f14e3c52ff4b409788754))

- **deps**: Update dependency astral-sh/uv to v0.13.1
  ([#46](https://github.com/breww-oss/django-deferred-migrations/pull/46),
  [`3978db7`](https://github.com/breww-oss/django-deferred-migrations/commit/3978db7ae499f82d4114ed028dd63b78f435b6a0))

- **deps**: Update dependency uv to v0.12.19
  ([#22](https://github.com/breww-oss/django-deferred-migrations/pull/22),
  [`61f4b5c`](https://github.com/breww-oss/django-deferred-migrations/commit/61f4b5c16bd372010a35487b74a94f9dc79985a7))

- **deps**: Update dependency uv to v0.12.20
  ([#27](https://github.com/breww-oss/django-deferred-migrations/pull/27),
  [`1639411`](https://github.com/breww-oss/django-deferred-migrations/commit/16394114f6c5280fc720c1fa733324e593eaa10a))

- **deps**: Update dependency uv to v0.12.21
  ([#29](https://github.com/breww-oss/django-deferred-migrations/pull/29),
  [`4c18bf6`](https://github.com/breww-oss/django-deferred-migrations/commit/4c18bf63116723345fd3dcc7c48557d4fd6a6251))

- **deps**: Update dependency uv to v0.13.4 [security]
  ([#45](https://github.com/breww-oss/django-deferred-migrations/pull/45),
  [`b0463c0`](https://github.com/breww-oss/django-deferred-migrations/commit/b0463c0b28325f1d6d11575506a2c7c2f72e05d6))

- **deps**: Update dependency zizmor to v1.31.0
  ([#47](https://github.com/breww-oss/django-deferred-migrations/pull/47),
  [`aa82703`](https://github.com/breww-oss/django-deferred-migrations/commit/aa82703dbbdad95658dda53f975aff86a08ed1bb))

- **deps**: Update dependency zizmor to v1.31.1
  ([#50](https://github.com/breww-oss/django-deferred-migrations/pull/50),
  [`f9ea434`](https://github.com/breww-oss/django-deferred-migrations/commit/f9ea4346fbb00922438ff26af228c635db21740b))

- **deps**: Update dependency zizmor to v1.32.0
  ([#64](https://github.com/breww-oss/django-deferred-migrations/pull/64),
  [`e8fbd5b`](https://github.com/breww-oss/django-deferred-migrations/commit/e8fbd5bd25f150f5a48ff2e88575de6d8a091437))

- **deps**: Update dependency zizmor to v1.33.1
  ([#76](https://github.com/breww-oss/django-deferred-migrations/pull/76),
  [`b2b485d`](https://github.com/breww-oss/django-deferred-migrations/commit/b2b485d7f3aa6a64ccf07355143db6a6d2da28d9))

- **deps**: Update ruff to v0.16.9
  ([#25](https://github.com/breww-oss/django-deferred-migrations/pull/25),
  [`a3515a5`](https://github.com/breww-oss/django-deferred-migrations/commit/a3515a54f19c8df98b5da2b9071c46a39f453757))

- **deps**: Update ruff to v0.17.0
  ([#31](https://github.com/breww-oss/django-deferred-migrations/pull/31),
  [`e40ccbd`](https://github.com/breww-oss/django-deferred-migrations/commit/e40ccbdabd3270a64484c68625cb12ba71f39b87))

- **deps**: Update ruff to v0.17.1
  ([#48](https://github.com/breww-oss/django-deferred-migrations/pull/48),
  [`5d15321`](https://github.com/breww-oss/django-deferred-migrations/commit/5d153216506b32d043ec6a2a7f4d35eefc07f1f4))

- **deps**: Update ruff to v0.17.2
  ([#58](https://github.com/breww-oss/django-deferred-migrations/pull/58),
  [`d9db1c9`](https://github.com/breww-oss/django-deferred-migrations/commit/d9db1c99282a59c160e235d25fdcd9df9c1b4868))

- **deps**: Update ruff to v0.17.3
  ([#60](https://github.com/breww-oss/django-deferred-migrations/pull/60),
  [`bfe6c36`](https://github.com/breww-oss/django-deferred-migrations/commit/bfe6c36510ec175b7217bff630ba8e94aa48d401))

- **deps**: Update ruff to v0.17.4
  ([#68](https://github.com/breww-oss/django-deferred-migrations/pull/68),
  [`e4fc3e7`](https://github.com/breww-oss/django-deferred-migrations/commit/e4fc3e7d16112bf111bdbe23f937689b91742ead))

- **deps**: Update ruff to v0.17.5
  ([#70](https://github.com/breww-oss/django-deferred-migrations/pull/70),
  [`068bd2d`](https://github.com/breww-oss/django-deferred-migrations/commit/068bd2ddf7cd61a73f8b51bf5c9b172d2d45c51f))

- **deps**: Update ruff to v0.17.6
  ([#75](https://github.com/breww-oss/django-deferred-migrations/pull/75),
  [`dc871eb`](https://github.com/breww-oss/django-deferred-migrations/commit/dc871eb28bee17c08625f0237378514bd95a6a69))

- **deps**: Update uv to v0.13.0
  ([#43](https://github.com/breww-oss/django-deferred-migrations/pull/43),
  [`f2ec9ee`](https://github.com/breww-oss/django-deferred-migrations/commit/f2ec9ee5915bc10a7f62645befde42c3189b1fef))

- **deps**: Update uv to v0.13.10
  ([#77](https://github.com/breww-oss/django-deferred-migrations/pull/77),
  [`c9cb7f9`](https://github.com/breww-oss/django-deferred-migrations/commit/c9cb7f99c59ef9145ff19745f66f78727c11cb29))

- **deps**: Update uv to v0.13.5
  ([#56](https://github.com/breww-oss/django-deferred-migrations/pull/56),
  [`ffdf634`](https://github.com/breww-oss/django-deferred-migrations/commit/ffdf63478805efb85e27c48dcf7ee4b40aad98c8))

- **deps**: Update uv to v0.13.6
  ([#61](https://github.com/breww-oss/django-deferred-migrations/pull/61),
  [`c709a9e`](https://github.com/breww-oss/django-deferred-migrations/commit/c709a9ed15da11839a9568f525bac97da133dd88))

- **deps**: Update uv to v0.13.7
  ([#65](https://github.com/breww-oss/django-deferred-migrations/pull/65),
  [`ce60308`](https://github.com/breww-oss/django-deferred-migrations/commit/ce60308f97fa1761cf1efc73cb4df3d17acdc2b7))

- **deps**: Update uv to v0.13.8
  ([#71](https://github.com/breww-oss/django-deferred-migrations/pull/71),
  [`3ea6963`](https://github.com/breww-oss/django-deferred-migrations/commit/3ea69630f2800e75997bfd1a89f77ec03d20afbd))

- **deps**: Update uv to v0.13.9
  ([#73](https://github.com/breww-oss/django-deferred-migrations/pull/73),
  [`ee50005`](https://github.com/breww-oss/django-deferred-migrations/commit/ee5000533f2a75ab09f8ccdba224a9d83d0f180b))

### Continuous Integration

- Group GitHub Actions and uv updates in Renovate
  ([#41](https://github.com/breww-oss/django-deferred-migrations/pull/41),
  [`a21ae71`](https://github.com/breww-oss/django-deferred-migrations/commit/a21ae7191b80cb62df1572a34dcb8c81257d5f46))

- Group GitHub Actions updates into one Renovate PR
  ([#41](https://github.com/breww-oss/django-deferred-migrations/pull/41),
  [`a21ae71`](https://github.com/breww-oss/django-deferred-migrations/commit/a21ae7191b80cb62df1572a34dcb8c81257d5f46))

- Group uv version updates into one Renovate PR
  ([#41](https://github.com/breww-oss/django-deferred-migrations/pull/41),
  [`a21ae71`](https://github.com/breww-oss/django-deferred-migrations/commit/a21ae7191b80cb62df1572a34dcb8c81257d5f46))

- Match the setup-node pin comment to its tag
  ([#80](https://github.com/breww-oss/django-deferred-migrations/pull/80),
  [`bf4b9e3`](https://github.com/breww-oss/django-deferred-migrations/commit/bf4b9e3fed41858f8c576ae50e1b319b5631e205))

- Test on Python 3.15 and fix the setup-node pin comment
  ([#80](https://github.com/breww-oss/django-deferred-migrations/pull/80),
  [`bf4b9e3`](https://github.com/breww-oss/django-deferred-migrations/commit/bf4b9e3fed41858f8c576ae50e1b319b5631e205))

- Test on Python 3.15 with Django 6.1
  ([#80](https://github.com/breww-oss/django-deferred-migrations/pull/80),
  [`bf4b9e3`](https://github.com/breww-oss/django-deferred-migrations/commit/bf4b9e3fed41858f8c576ae50e1b319b5631e205))

- Trigger checks ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))

- **deps**: Update actions/create-github-app-token action to v3.3.0
  ([#44](https://github.com/breww-oss/django-deferred-migrations/pull/44),
  [`70e994b`](https://github.com/breww-oss/django-deferred-migrations/commit/70e994bb7549ef6696081ee20afaa0e663ce9bc2))

- **deps**: Update actions/setup-node digest to 949feb2
  ([#37](https://github.com/breww-oss/django-deferred-migrations/pull/37),
  [`b6bf4d9`](https://github.com/breww-oss/django-deferred-migrations/commit/b6bf4d935852fe0d5fcc6c138755e4bc1e8159d2))

- **deps**: Update astral-sh/setup-uv action to v10.2.0
  ([#21](https://github.com/breww-oss/django-deferred-migrations/pull/21),
  [`3bf0f39`](https://github.com/breww-oss/django-deferred-migrations/commit/3bf0f39c0a302493ce12a0aef69e0401d56d1fe0))

- **deps**: Update astral-sh/setup-uv action to v10.3.1
  ([#55](https://github.com/breww-oss/django-deferred-migrations/pull/55),
  [`9b64fbc`](https://github.com/breww-oss/django-deferred-migrations/commit/9b64fbc99d10537440ee77e4b33dec867b5a3df0))

- **deps**: Update astral-sh/setup-uv action to v10.3.2
  ([#57](https://github.com/breww-oss/django-deferred-migrations/pull/57),
  [`3ab0b88`](https://github.com/breww-oss/django-deferred-migrations/commit/3ab0b881497f96cb7b1e4da9f508d3baae265397))

- **deps**: Update astral-sh/setup-uv action to v10.3.3
  ([#62](https://github.com/breww-oss/django-deferred-migrations/pull/62),
  [`842dacf`](https://github.com/breww-oss/django-deferred-migrations/commit/842dacf4255679449e3c3ecb87f3e1c741bad87d))

- **deps**: Update dependency astral-sh/uv to v0.12.19
  ([#23](https://github.com/breww-oss/django-deferred-migrations/pull/23),
  [`a6ca3a7`](https://github.com/breww-oss/django-deferred-migrations/commit/a6ca3a7983b29cb7cffeb3d708916c47a7194e65))

- **deps**: Update dependency astral-sh/uv to v0.12.20
  ([#28](https://github.com/breww-oss/django-deferred-migrations/pull/28),
  [`943c3e0`](https://github.com/breww-oss/django-deferred-migrations/commit/943c3e007dae1ab47ea44f208b22647f74d13f0f))

- **deps**: Update dependency astral-sh/uv to v0.12.21
  ([#30](https://github.com/breww-oss/django-deferred-migrations/pull/30),
  [`80a445c`](https://github.com/breww-oss/django-deferred-migrations/commit/80a445cfb5de73f04b61bca78996afc44652b3cb))

- **deps**: Update dependency node to v26
  ([#53](https://github.com/breww-oss/django-deferred-migrations/pull/53),
  [`9645c27`](https://github.com/breww-oss/django-deferred-migrations/commit/9645c27c6d21e7423e15016eb56037f3d5571673))

- **deps**: Update github actions
  ([#74](https://github.com/breww-oss/django-deferred-migrations/pull/74),
  [`ae6e673`](https://github.com/breww-oss/django-deferred-migrations/commit/ae6e673e65dc671a12c7fbe57d9df962f97ff909))

- **deps**: Update github actions
  ([#42](https://github.com/breww-oss/django-deferred-migrations/pull/42),
  [`7079dbd`](https://github.com/breww-oss/django-deferred-migrations/commit/7079dbd1e0466696da097a78f5e88424cc86d4ff))

- **deps**: Update github/codeql-action action to v4.38.2
  ([#24](https://github.com/breww-oss/django-deferred-migrations/pull/24),
  [`4ae8b0a`](https://github.com/breww-oss/django-deferred-migrations/commit/4ae8b0a05bdb2a83274b25563d738062de4f8a1c))

- **deps**: Update github/codeql-action action to v4.39.0
  ([#49](https://github.com/breww-oss/django-deferred-migrations/pull/49),
  [`300219b`](https://github.com/breww-oss/django-deferred-migrations/commit/300219b5512fa8c724309d21c88477d9432aba14))

- **deps**: Update github/codeql-action action to v4.39.1
  ([#54](https://github.com/breww-oss/django-deferred-migrations/pull/54),
  [`9279749`](https://github.com/breww-oss/django-deferred-migrations/commit/9279749173eecc1d242ecaeff849045385744493))

- **deps**: Update github/codeql-action action to v4.39.2
  ([#66](https://github.com/breww-oss/django-deferred-migrations/pull/66),
  [`ac0ce01`](https://github.com/breww-oss/django-deferred-migrations/commit/ac0ce01a6d850daf29cbddd2beed9e89d571be19))

- **deps**: Update github/codeql-action action to v4.39.3
  ([#67](https://github.com/breww-oss/django-deferred-migrations/pull/67),
  [`ee502f4`](https://github.com/breww-oss/django-deferred-migrations/commit/ee502f48f8399fff0b21da4dc326e99c16ded926))

- **deps**: Update github/codeql-action action to v4.39.5
  ([#78](https://github.com/breww-oss/django-deferred-migrations/pull/78),
  [`acb5283`](https://github.com/breww-oss/django-deferred-migrations/commit/acb5283cf9bc4e3bf4c6c7ae8beaa4006cfc7a9c))

- **deps**: Update ossf/scorecard-action action to v2.5.0
  ([#40](https://github.com/breww-oss/django-deferred-migrations/pull/40),
  [`d23f8ca`](https://github.com/breww-oss/django-deferred-migrations/commit/d23f8caadae5ca50eee01e7a05ba3e043d9b2189))

- **deps**: Update pypa/gh-action-pypi-publish action to v1.14.3
  ([#52](https://github.com/breww-oss/django-deferred-migrations/pull/52),
  [`07dc022`](https://github.com/breww-oss/django-deferred-migrations/commit/07dc0224b1d7fe29dbdf5c1e08a74fd3234e43e5))

### Features

- Stop foreign key drops deadlocking pre-deploy migrations
  ([#79](https://github.com/breww-oss/django-deferred-migrations/pull/79),
  [`8f7b73c`](https://github.com/breww-oss/django-deferred-migrations/commit/8f7b73ce3886e2913b0fcc45ba249093f597904e))


## v1.0.0 (2026-09-28)

### Build System

- Mark the package Production/Stable ahead of 1.0.0
  ([`cb4bbb3`](https://github.com/breww-oss/django-deferred-migrations/commit/cb4bbb31f91991b4e68053ebbacb672cfbba2f37))

### Chores

- Add a CODEOWNERS file ([#16](https://github.com/breww-oss/django-deferred-migrations/pull/16),
  [`2e7a49e`](https://github.com/breww-oss/django-deferred-migrations/commit/2e7a49e436da21d63d3f4195d1360599e72b2f5c))

- Have Renovate open PRs for OSV vulnerabilities
  ([#16](https://github.com/breww-oss/django-deferred-migrations/pull/16),
  [`2e7a49e`](https://github.com/breww-oss/django-deferred-migrations/commit/2e7a49e436da21d63d3f4195d1360599e72b2f5c))

- **deps**: Lock file maintenance
  ([#18](https://github.com/breww-oss/django-deferred-migrations/pull/18),
  [`b8cca05`](https://github.com/breww-oss/django-deferred-migrations/commit/b8cca05558bd3483a6b422b8708471cc7165ff82))

- **deps**: Update click to 8.5.0 to fix PYSEC-2026-2132
  ([#16](https://github.com/breww-oss/django-deferred-migrations/pull/16),
  [`2e7a49e`](https://github.com/breww-oss/django-deferred-migrations/commit/2e7a49e436da21d63d3f4195d1360599e72b2f5c))

- **deps**: Update pre-commit hook alessandrojcm/commitlint-pre-commit-hook to v9.27.0
  ([#17](https://github.com/breww-oss/django-deferred-migrations/pull/17),
  [`373630c`](https://github.com/breww-oss/django-deferred-migrations/commit/373630c81a1dc1e7387bc6e4e7bdfdf7076987cf))

### Continuous Integration

- Attach SLSA build provenance to each GitHub release
  ([#16](https://github.com/breww-oss/django-deferred-migrations/pull/16),
  [`2e7a49e`](https://github.com/breww-oss/django-deferred-migrations/commit/2e7a49e436da21d63d3f4195d1360599e72b2f5c))

- **deps**: Update actions/create-github-app-token action to v3
  ([#14](https://github.com/breww-oss/django-deferred-migrations/pull/14),
  [`f126f82`](https://github.com/breww-oss/django-deferred-migrations/commit/f126f82dab3c02a9b5fd7f8c6208ffc0ee61ea38))

### Documentation

- Add security, contributing and pull request templates
  ([#20](https://github.com/breww-oss/django-deferred-migrations/pull/20),
  [`39202d3`](https://github.com/breww-oss/django-deferred-migrations/commit/39202d361d2787e8b0aef7cf9f010ecc45567eec))

- Add the logo to the README, with light and dark variants
  ([`bcb1daf`](https://github.com/breww-oss/django-deferred-migrations/commit/bcb1dafe7846a977e6b9b3646b3a495341b994d1))


## v0.2.0 (2026-09-26)

### Bug Fixes

- Handle partial indexes and quoted tables in unique naming
  ([`3c242ec`](https://github.com/breww-oss/django-deferred-migrations/commit/3c242eccd340fae338dfc5334261579db04e6bc0))

- Name a unique field added concurrently as Django's AddField would
  ([`095bdb2`](https://github.com/breww-oss/django-deferred-migrations/commit/095bdb2f2aff20797a9c10e91ef8457133ba7b74))

### Chores

- Add review lenses for multi-agent code review
  ([`8b979b6`](https://github.com/breww-oss/django-deferred-migrations/commit/8b979b6b03d2f72b0c307eae6702c5137c02de38))

- **deps**: Update ruff to v0.16.8
  ([`4fe73c0`](https://github.com/breww-oss/django-deferred-migrations/commit/4fe73c003e220d33197156cbe76a63e8efddf090))

### Continuous Integration

- Add an all-checks-pass gate job for the ruleset to require
  ([`e69fc25`](https://github.com/breww-oss/django-deferred-migrations/commit/e69fc253b38131a694be91956825a937380326de))

- Add zizmor, dependency review and OpenSSF Scorecard
  ([`6a39dae`](https://github.com/breww-oss/django-deferred-migrations/commit/6a39dae87336585873663d76016e025ab2a239fd))

- Allow the release to be dispatched manually
  ([#15](https://github.com/breww-oss/django-deferred-migrations/pull/15),
  [`c2f3162`](https://github.com/breww-oss/django-deferred-migrations/commit/c2f31620e49af2828dee1643b887af988f41e63a))

- Configure Renovate
  ([`9c87ccd`](https://github.com/breww-oss/django-deferred-migrations/commit/9c87ccd17b69584d613e4573bad7d5eb39200c22))

- Dispatch CI for the workflow change above
  ([#15](https://github.com/breww-oss/django-deferred-migrations/pull/15),
  [`c2f3162`](https://github.com/breww-oss/django-deferred-migrations/commit/c2f31620e49af2828dee1643b887af988f41e63a))

- Push the release commit with a dedicated GitHub App token
  ([`f8504ad`](https://github.com/breww-oss/django-deferred-migrations/commit/f8504ad83aef98061f08dabb5655e63dabcb8755))

- Restrict the test workflow's token to read-only contents
  ([`ff69335`](https://github.com/breww-oss/django-deferred-migrations/commit/ff69335cb97dc731ac878ebb5c6bf399891d1f40))

- Test Django 5.2 on Python 3.14
  ([`a3d1969`](https://github.com/breww-oss/django-deferred-migrations/commit/a3d196964917753a9604f0dc8177054c1ea6499a))

- **deps**: Pin dependencies
  ([`117e75a`](https://github.com/breww-oss/django-deferred-migrations/commit/117e75a6331e031b2f8ed9a22e81aa8462428806))

- **deps**: Update actions/checkout action to v7
  ([`8275529`](https://github.com/breww-oss/django-deferred-migrations/commit/827552974992014ec27ea9cb8e69c08c10db3221))

- **deps**: Update actions/setup-node action to v7
  ([`522ef43`](https://github.com/breww-oss/django-deferred-migrations/commit/522ef437eac5c640728dc8077d5d9a228a46b770))

- **deps**: Update astral-sh/setup-uv action to v10
  ([`ee22c0e`](https://github.com/breww-oss/django-deferred-migrations/commit/ee22c0e53bf8b93807d1069c03c332a83e825007))

- **deps**: Update dependency node to v24
  ([`4b3e3c7`](https://github.com/breww-oss/django-deferred-migrations/commit/4b3e3c7eddfe1d2cf1465ae0b1c62ffaa28f1370))

- **deps**: Update github artifact actions
  ([`19ea532`](https://github.com/breww-oss/django-deferred-migrations/commit/19ea5320872a38afcde48a3214e5f0d929f02f4d))

### Documentation

- Correct the E008 fix and describe what the parity tests check
  ([`ac415ba`](https://github.com/breww-oss/django-deferred-migrations/commit/ac415ba6136864f437047e7a165f39d0b047e11b))

### Features

- Add --database to fix_deploy_safety
  ([`5186fa5`](https://github.com/breww-oss/django-deferred-migrations/commit/5186fa5821847f8c30ee4cdf68862159fe3ebb06))

### Testing

- Compare generated migrations end to end against Django's
  ([`e897c2b`](https://github.com/breww-oss/django-deferred-migrations/commit/e897c2beb9d68c264182f016834ba107ac5a566c))

- Leave the test database clean so --reuse-db runs pass
  ([`0ea35dc`](https://github.com/breww-oss/django-deferred-migrations/commit/0ea35dc67e512b0d8a9682f7bd4a8ab4ce1257a8))


## v0.1.0 (2026-09-21)

- Initial Release
