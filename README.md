# NomenMatch

NomenMatch (renamed from MyMatch) is a tool for taxonomists to match a set of species names against other sets with certain authority. It returns matched names, ids, usage status, and links to original sources. So not only the matched results, users can also know about differences of name usage among different sources.
This is important because we believe that there is no absolute right or wrong, and only different perspectives in taxonomy. This tool provides easily references for taxonomists.

The matching algorithm is derived from taxamatch of Tony Rees (http://www.cmar.csiro.au/datacentre/taxamatch.htm), with some adjustment in workflow and parameters. The major change is that NomenMatch can handle trinomial names.
We developed our own name similarity calculation function, based on [levenshitein distance](https://en.wikipedia.org/wiki/Levenshtein_distance) and cross-ranked comparison (e.g. species to subspecies and vise versa) to make sure the order of matched results make sense to taxonomists.

Compared to the [original version (v1)](https://github.com/TaiBIF/NomenMatch/tree/master), this version (v2) also supports:

1. matching name of higher ranks such as order, family, genus
2. matching common names (in traditional chinese)

> **Note**
> The original version (v1) has been discontinued and removed from this branch. Only v2 is maintained.
> For the v1 code, please refer to the [master branch](https://github.com/TaiBIF/NomenMatch/tree/master).
> `https://match.taibif.tw/` now shows a discontinuation notice and redirects to `/v2/index.html`.

## Project layout

```
.
├── docker-compose.yml       # local development
├── production.yml           # production (match.taibif.tw, with Traefik + updater)
├── Makefile                 # shortcuts for docker-compose
├── compose/                 # nginx / php / solr config used by docker-compose
├── updater/                 # TaiCOL auto-update service (POST /api/trigger-update)
├── scripts/                 # scripts for generating source data (GBIF; TaiCOL is updated daily by updater/)
└── v2/                      # NomenMatch web app & API
    ├── api.php, count.php   # public PHP entries
    ├── conf/                # solr_endpoint, error messages
    ├── include/             # matching functions
    ├── workspace/           # import / clean scripts for solr
    └── source-data/         # source data csv & sources.csv (not tracked)
```

All docker-compose commands are run in the **repository root**, which is mounted as `/code` in the containers.

## Installing

1) build image

```bash
 $ docker compose build
```

2) run devel

```bash
 $ docker compose up -d
```

3) create solr core & set custom config (only first time)

```bash
  $ docker compose exec solr bash
  $ ./bin/solr create_core -c taxa
  $ cp /compose/solr/solrconfig.xml /var/solr/data/taxa/conf
  $ cp /compose/solr/managed-schema /var/solr/data/taxa/conf
  $ exit
  $ docker compose restart solr
```

4) prepare data

- prepare source data csv and put it in `v2/source-data` folder
- make sure `v2/source-data/sources.csv` exists and maps source id to source info (see [Describe source data](#describe-source-data))

5) import data (example: TaiCOL)

```bash
  $ docker compose exec php bash
  $ cd /code/v2/workspace
  $ php ./importChecklistToSolr.php ../source-data/<taicol-checklist.csv> taicol_2
```

Run in background

```bash
  $ docker compose exec -d -u 0 php bash -c 'cd /code/v2/workspace && nohup php ./importChecklistToSolr.php ../source-data/<file-name> <source_id> &> /code/output'
```

> **Note**
> `taicol_2` is the source_id for [new TaiCOL](https://taicol.tw), which is distinguished from `taicol` used by [original TaiCOL](https://taibnet.sinica.edu.tw/).

## Production

```bash
  $ make prod-build
  $ make prod-up
```

When importing data on the production server, use `docker compose -f production.yml exec php bash` instead.

### TaiCOL auto update

The `updater` service (`updater/app.py`) runs `updater/update_nomenmatch_data.py` when it receives `POST /api/trigger-update`, and reports the latest run via `GET /api/trigger-update/status`.

- API key: `UPDATER_API_KEY` in `/home/ubuntu/.env`
- status file: `v2/source-data/taicol_update_status.json`
- watermark file: `v2/source-data/taicol_watermark.txt` (only advanced when the whole update succeeds)

## Source data format

Tab seperated, no header.
Column definition:
- namecode
- accepted_namecode
- scientific_name (full name or canonical form is ok)
- name_url_id (the id which can be used to create a valid url to a taxon name page)
- accepted_name_url_id (the id which can be used to create a valid url to an accepted taxon name page, if the name is a synonym)
- common_name_c
- taxon_rank
- genus
- family
- order
- class
- phylum
- kingdom
- simple_name
- name_status

> **Note**
> example code for generating source data could be found in `./scripts` folder.

## Describe source data

`v2/source-data/sources.csv` (tab seperated).
Column definition:
- source_id
- source_name
- url_base (when combined with [accepted] name_url_id, it becomes valid url for the taxon)
- citation format
- source data page
- date (of source data fetched, downloaded, or created)

## Delete source data in solr

Under `/code/v2/workspace`, run

```
php clean_source.php {source_id}
```

to remove a specific source from solr, or run

```
php clean_source.php all
```

to remove all sources at once.
If this script doesn't work, usually it means java heap space out of memory. Try to restart solr and then run again.

## Demo

- [NomenMatch](https://match.taibif.tw/v2/index.html)

Special thanks to Cheng-Tao Lin (mutolisp [at] gmail.com) for documentations and ui refining.

## License

This project is licensed under the terms of the GPLv3 (http://www.gnu.org/licenses/gpl-3.0.en.html) license.

Copyright (C) 2015 Jason Guan-Shuo Mai (trashmai [at] gmail.com)

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <http://www.gnu.org/licenses/>.