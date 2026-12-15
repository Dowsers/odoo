# Odoo sous Docker (branche `odoowsers`)

Cette branche contient le code exact du serveur Odoo, qui tourne sous Docker depuis le 14/11/2026. Les fichiers
ci-dessous construisent l'image, lancent la production et permettent de la réinstaller sur une autre machine.

| Fichier | Rôle |
|---|---|
| `scripts/run_prod.sh` | Lance la production et la met au niveau des sources : construction de l'image, mise à jour des modules, démarrage, publication HTTPS |
| `scripts/tests/test_run_prod.sh` | Tests de `run_prod.sh`, sans Docker ni Odoo |
| `Dockerfile`, `.dockerignore` | Image Odoo construite à partir de cette branche |
| `docker-compose.yml` | Odoo, PostgreSQL 18 et la redirection HTTP vers HTTPS |
| `.env.example` | Modèle du fichier `.env` (mots de passe, adresse HTTPS), jamais commité |
| `docker/entrypoint.sh`, `docker/odoo.conf.template`, `docker/wait-for-psql.py` | Démarrage du conteneur : configuration écrite à partir de l'environnement, attente de PostgreSQL |
| `docker/restore.sh`, `docker/restore_db.py` | Chargement d'une sauvegarde dans la pile Docker |
| `docker/upgrade_exclude.txt` | Modules que `run_prod.sh` ne met pas à jour |
| `docker/tailscale_https.sh` | Publication en HTTPS par Tailscale |
| `docker/redirect_https.py` | Redirection des anciennes adresses HTTP vers HTTPS |
| `docker/host/` | HTTPS pour un Odoo installé sans Docker |

## Lancer la production

```
scripts/run_prod.sh             # met la production au niveau des sources, démarre tout et publie l'adresse HTTPS
scripts/run_prod.sh status      # état des conteneurs et de la publication HTTPS
scripts/run_prod.sh logs        # journal d'Odoo en continu
scripts/run_prod.sh restart     # redémarre Odoo
scripts/run_prod.sh update      # la même chose, en reconstruisant toujours l'image
scripts/run_prod.sh stop        # arrête les conteneurs ; les données restent dans les volumes
```

`run_prod.sh` vérifie `docker-compose.yml` et `.env`, construit l'image si elle manque ou si les sources ont changé,
met à jour les modules dont le code a changé de version, démarre PostgreSQL, Odoo et la redirection, attend qu'Odoo
réponde, puis configure Tailscale. Quand rien n'a changé, il ne touche pas à l'Odoo qui tourne. Après un redémarrage
de la machine, Docker relance seul les conteneurs : aucune commande n'est nécessaire.

## Ce que l'image reproduit

| Élément | Installation d'origine (paquet Debian) | Image |
|---|---|---|
| Système, Python | Debian 12, Python 3.11 | `debian:bookworm-slim`, Python 3.11 |
| Bibliothèques Python | Paquets `python3-*` de Debian 12, `python3-psycopg2` du dépôt PGDG | Les mêmes paquets, aux mêmes versions |
| PostgreSQL | 18.7, base `database`, collation C | `postgres:18` (18.7), base restaurée à l'identique |
| wkhtmltopdf | 0.12.6 de Debian | Le même paquet |
| Code Odoo et modules | Paquet Debian 19.0.20260128 modifié à la main | Cette branche, qui en est la copie |
| Configuration | `db_name = database`, sans workers, `proxy_mode` | Identique |

Différences voulues : nouveaux mots de passe PostgreSQL et maître (fichier `.env`) ; filestore dans le volume
`odoo-data`, base dans le volume `db-data` ; le paquet `python3-lxml-html-clean`, installé à la main pour satisfaire
le paquet Debian d'Odoo, est inutile sous Debian 12 et n'est pas repris, pas plus que les outils de test et
d'administration du système.

## Installer sur une nouvelle machine

Prérequis : Docker Engine avec le plugin `docker compose`, Tailscale connecté au réseau des utilisateurs, 2 Go de RAM
et 10 Go de disque.

```
git clone --depth 1 --branch odoowsers https://github.com/Dowsers/odoo.git
cd odoo
cp .env.example .env        # puis remplacer les trois valeurs
chmod 600 .env
docker compose config -q    # vérifie docker-compose.yml et .env
docker compose build
```

`--depth 1` évite de télécharger les 4,8 Go d'historique du dépôt.

## Restaurer une sauvegarde

Les sauvegardes sont celles du dépôt privé des sauvegardes, dossier `DB_RECOVERY` (script
`backup/odoo_backup.sh` de ce dépôt). Elles contiennent la base et les pièces jointes.

```
docker/restore.sh /chemin/database_AAAA-MM-JJ_HH-MM-SS.zip          # à l'identique
docker/restore.sh -n /chemin/database_AAAA-MM-JJ_HH-MM-SS.zip       # copie de test neutralisée
docker/restore.sh -f /chemin/database_AAAA-MM-JJ_HH-MM-SS.zip       # remplace la base existante
```

- **Sans `-n`**, la base revient à l'identique : même identifiant, même clé secrète (les sessions et les liens signés
  restent valides), même adresse. C'est le mode de la migration et de la reprise après sinistre. La commande
  `odoo db load` d'Odoo ne convient pas : elle traite toujours la base comme une copie et change ces valeurs.
- **Avec `-n`**, la copie reçoit un nouvel identifiant, n'envoie pas d'e-mails et ses actions planifiées sont
  désactivées. Pour la lancer à côté de la production, utiliser un autre projet et d'autres ports :
  ```
  export COMPOSE_PROJECT_NAME=odoo-test COMPOSE_ENV_FILES=.env.test    # .env.test : ODOO_PORT=8070, REDIRECT_PORT=8067
  docker/restore.sh -n /chemin/sauvegarde.zip && docker compose up -d --wait
  docker compose down -v                                              # supprime la copie et ses volumes
  ```

## Migrer vers une autre machine

1. Répéter sur la machine cible avec une copie neutralisée (voir ci-dessus).
2. Sur la machine d'origine, hors des heures d'utilisation : couper l'accès des utilisateurs, faire la sauvegarde
   finale, puis tout arrêter.
   ```
   tailscale serve reset                                       # plus personne n'accède à Odoo
   <dépôt des sauvegardes>/backup/odoo_backup.sh --no-push     # sauvegarde finale
   scripts/run_prod.sh stop
   systemctl disable --now odoo-backup.timer
   ```
   Copier vers la machine cible le dernier fichier de `DB_RECOVERY/daily/`.
3. Sur la machine cible : `docker/restore.sh -f /chemin/sauvegarde.zip`, puis `scripts/run_prod.sh`.
4. Reprendre le nom Tailscale, pour que l'adresse des utilisateurs ne change pas : sur l'ancienne machine
   `tailscale serve reset` et `tailscale set --hostname=odoo-ancien` ; sur la nouvelle
   `tailscale set --hostname=odoo`, puis `scripts/run_prod.sh`. Tailscale obtient le certificat à la première
   connexion, en une trentaine de secondes.
5. Réactiver la sauvegarde automatique sur la machine cible : cloner le dépôt des sauvegardes, écrire
   `COMPOSE_DIR=/chemin/vers/odoo` dans `/etc/odoo-backup.conf`, lancer `backup/install.sh`.

Contrôles après une bascule :

- `https://<machine>.<tailnet>.ts.net/web/login` répond, avec un certificat valide.
- Une ancienne adresse en `http://…:8069/…` est renvoyée vers HTTPS.
- Connexion d'un utilisateur, ouverture d'une pièce jointe, génération d'un PDF.
- `scripts/run_prod.sh logs` sans erreur ; Paramètres > Technique > Actions planifiées : dates d'exécution récentes.

## HTTPS

Aucun port n'est ouvert vers l'extérieur. Docker publie Odoo sur `127.0.0.1:8069` et la redirection sur
`127.0.0.1:8068`. `docker/tailscale_https.sh`, appelé par `run_prod.sh`, configure Tailscale Serve sur la machine
hôte :

| Adresse | Destination |
|---|---|
| `https://<machine>.<tailnet>.ts.net` | Odoo. Tailscale obtient et renouvelle seul le certificat. |
| `http://<machine>…` (port 80) et `http://<machine>…:8069` | Redirection 308 vers l'adresse HTTPS, chemin conservé |

Odoo fonctionne avec `proxy_mode = True`. Trois paramètres système, enregistrés dans la base donc repris par une
restauration, complètent le réglage :

| Paramètre | Valeur | Rôle |
|---|---|---|
| `web.base.url` | l'adresse HTTPS | Liens des e-mails |
| `web.base.url.freeze` | `True` | Empêche Odoo de remplacer cette adresse à la connexion d'un administrateur |
| `report.url` | `http://127.0.0.1:8069` | La génération des PDF charge ses ressources en local |

Si l'adresse change, mettre à jour `web.base.url` (Paramètres > Technique > Paramètres système) et `HTTPS_URL`
dans `.env`.

## Exploitation

```
docker compose exec odoo odoo shell --no-http             # console Odoo
docker compose exec odoo odoo db dump database - > sauvegarde.zip
docker compose exec db psql -U odoo -d database           # console SQL
```

Mettre à jour le code ou un module :

```
git pull                  # ou modifier les sources de la branche
scripts/run_prod.sh       # reconstruit l'image, met à jour les modules, relance Odoo
```

- **Image.** Elle porte l'empreinte des sources dont elle vient : le commit git, complété d'une empreinte des
  modifications locales. `run_prod.sh` la reconstruit quand cette empreinte n'est plus celle des sources présentes.
  Sans dépôt git lisible, seul `scripts/run_prod.sh update` la reconstruit.
- **Modules.** `run_prod.sh` met à jour les modules installés dont la version du code (`version` du manifeste)
  dépasse celle de la base, comme `odoo module upgrade all --outdated`. Un changement de module n'atteint donc la base
  que si la version de son manifeste augmente. Odoo est arrêté le temps de la mise à jour.
- **Modules laissés de côté.** `docker/upgrade_exclude.txt` liste les modules que `run_prod.sh` ne met pas à jour ; il
  les rappelle à chaque lancement. Y figurent `account_peppol` et `project_sms`, en retard depuis l'installation
  d'origine : la mise à jour du premier demande la bibliothèque Python `phonenumbers`, absente de l'image.
- **Échec.** Si la mise à jour d'un module échoue, `run_prod.sh` relance Odoo, affiche la fin du journal et se termine
  en erreur : Odoo tourne alors avec le nouveau code sur une base qui n'est pas à jour.
- **Suppressions.** Après une mise à jour, `run_prod.sh` affiche les lignes « Deleting », « ERROR » et « CRITICAL »
  du journal. La répétition décrite ci-dessous reste à faire avant de fusionner la release : une fois le code sur la
  branche, `git pull` puis `run_prod.sh` l'appliquent sans autre garde-fou.
- Mettre à jour un module à la main : `docker compose exec odoo odoo module upgrade <module>`, puis
  `scripts/run_prod.sh restart`.
- À la fin d'une mise à jour, Odoo supprime les enregistrements qui portent un identifiant XML du module et que ses
  fichiers ne déclarent plus. Un enregistrement créé directement en base sous un identifiant du module disparaît donc
  à la première mise à jour : le déclarer d'abord dans les fichiers de données du module, avec le même identifiant.
- Avant de mettre à jour un module en production, répéter la mise à jour sur une copie neutralisée d'une sauvegarde
  récente (voir « Restaurer une sauvegarde »), avec l'image construite à partir du code à déployer :
  ```
  export COMPOSE_PROJECT_NAME=odoo-test COMPOSE_ENV_FILES=.env.test
  docker compose build
  docker/restore.sh -n /chemin/sauvegarde.zip
  docker compose run --rm odoo odoo module upgrade <module> 2>&1 | grep -E 'Deleting | ERROR | CRITICAL '
  docker compose down -v
  ```
  La commande `grep` ne doit rien afficher : chaque ligne « Deleting … » est un enregistrement que la mise à jour
  supprimerait en production.
- `hr_appraisal_custom` : jusqu'à la version 19.0.1.0.0, ses groupes, ses règles et droits d'accès, ses menus, son
  action planifiée, ses modèles d'e-mail, son modèle d'entretien et plusieurs vues et actions n'existaient qu'en base.
  Sa mise à jour les supprimait : 91 enregistrements sur une copie neutralisée de la sauvegarde du 06/12/2026. Depuis
  la version 19.0.1.1.0, le module les déclare avec les identifiants qu'ils ont en base. Vérifié sur la même copie,
  en comparant avant et après la mise à jour les identifiants XML, les menus, les règles, les droits d'accès, les
  groupes et leurs membres, les actions, les vues, les actions planifiées, les modèles d'e-mail et le nombre de lignes
  de chaque table : rien n'est supprimé ni dupliqué. Seules différences relevées : la version du module ; le
  marqueur `noupdate` posé sur les identifiants de 3 champs et de 29 valeurs de sélection que le code ne déclare plus
  (`migrations/19.0.1.1.0/pre-keep-legacy-fields.py`) ; et ce que laisse toute mise à jour (une demande de nettoyage
  automatique, un signal de rechargement). Le marqueur empêche Odoo de supprimer ces champs et ces valeurs ; les
  supprimer ou non reste à décider.
- `hr_appraisal_custom` 19.0.1.2.0 : deux types d'entretien (entretien d'appréciation, entretien professionnel),
  reprise des objectifs et des compétences de l'entretien précédent, traduction française. Le code déclare de nouveau
  13 des valeurs de sélection conservées ci-dessus, dont le marqueur `noupdate` est retiré
  (`migrations/19.0.1.2.0/pre-follow-redeclared-values.py`), et remplace les quatre niveaux de maîtrise « 1 » à
  « 4 » par ceux du formulaire d'entretien : la description des anciens niveaux est conservée par le même marqueur
  (`pre-keep-replaced-levels.py`), qui reporte aussi les compétences déjà évaluées sur le niveau le plus proche. Là
  où le français est installé, le modèle d'entretien par défaut et ses critères, créés en anglais, sont renommés, y
  compris sur les entretiens existants (`post-translate-stock-criteria.py`) ; ce qui a été renommé à la main n'est
  pas touché. Répété sur la copie neutralisée de la sauvegarde du 06/12/2026, d'abord portée en 19.0.1.1.0 : la
  commande `grep` n'affiche rien, aucune ligne de la base n'est supprimée, les entretiens existants reçoivent le
  type « entretien d'appréciation » et chaque utilisateur voit les mêmes entretiens qu'avant.
- `hr_appraisal_custom` 19.0.1.2.1 : les choix de liste que le code ne déclare plus sont retirés de la base
  (`migrations/19.0.1.2.1/pre-remove-obsolete-choices.py`). Les versions 19.0.1.1.0 et 19.0.1.2.0 les y avaient
  conservés, et trois listes les proposaient encore : le niveau de maîtrise d'une compétence (9 choix au lieu de 4),
  l'état d'un but (7 au lieu de 4) et la fréquence des entretiens d'un salarié (6 au lieu de 4). Les enregistrements
  qui portent un ancien choix reçoivent d'abord celui qui le remplace : les salariés dont la fréquence était l'ancien
  « Yearly » passent à « Annuelle », ce que l'action planifiée appliquait déjà. Répété sur la copie neutralisée de la
  sauvegarde du 06/12/2026, portée en 19.0.1.2.0 par le même chemin que la production : la commande `grep` n'affiche
  rien ; en comparant toutes les lignes de la base avant et après, seuls les 20 anciens choix et leurs identifiants
  XML sont supprimés ; les 27 listes du module proposent en français les choix du code, et eux seuls ; chaque
  utilisateur voit les mêmes entretiens qu'avant. Le marqueur `noupdate` ne reste que sur les 3 anciens champs.
- `hr_appraisal_custom` 19.0.1.3.0 : le bouton « Reprendre l'entretien précédent » sert aussi à l'entretien
  professionnel. Il remplit les réponses encore vides avec celles de l'entretien professionnel précédent du salarié
  (évolution professionnelle, formation, valeurs et RSE) et reprend ses besoins de formation ; rien de ce qui est
  déjà saisi n'est remplacé, et les dates, les notes et l'accusé de réception ne sont pas repris. À la différence de
  l'entretien d'appréciation, rien n'est repris à la création : ces réponses sont celles que le salarié a données
  au responsable de l'époque, et seul un utilisateur qui peut lire l'entretien précédent peut les reprendre, à sa
  demande. L'aide du champ « Entretien précédent » est reformulée
  (`migrations/19.0.1.3.0/pre-forget-reworded-help.py`, voir la règle sur les traductions ci-dessous). Répété sur la
  copie neutralisée de la sauvegarde du 06/12/2026, portée en 19.0.1.2.1 par le même chemin que la production : la
  commande `grep` n'affiche rien ; en comparant toutes les lignes de la base avant et après, aucune n'est
  supprimée, et seuls changent l'aide de ce champ, la vue du formulaire et la version du module ; l'aide s'affiche
  dans sa nouvelle traduction ; les 29 listes du module proposent en français les choix du code.
- `hr_appraisal_custom` 19.0.1.3.1 : six choix de liste s'affichaient sans traduction. Cinq viennent des deux listes
  que l'entretien hérite des activités d'Odoo : l'état de l'activité (« En retard », « Aujourd'hui », « Planifié ») et
  son type d'exception (« Alerte », « Erreur »), visibles quand on regroupe, filtre ou exporte les entretiens par
  état d'activité. Le sixième est le « 0 % » de l'avancement d'un but, resté « 0% » à côté de « 25 % ». Pas de
  migration : la base n'a aucune traduction pour ces choix, la mise à jour charge celles du fichier (voir la règle
  sur l'export ci-dessous). Répété sur la copie neutralisée de la sauvegarde du 06/12/2026, portée en 19.0.1.3.0 par
  le même chemin que la production : la commande `grep` n'affiche rien ; en comparant toutes les lignes de la base
  avant et après, aucune n'est supprimée, et seuls changent la traduction de ces six choix et la version du module,
  avec ce que laisse toute mise à jour ; chaque choix des 29 listes du module s'affiche avec la traduction du fichier.
- `hr_appraisal_custom` 19.0.1.4.0 : un entretien terminé se télécharge en PDF (bouton « Télécharger le PDF », affiché
  au statut « Terminé »). Le document suit la présentation des documents de la société : couverture bleu nuit avec le
  titre et le logo, puis les rubriques du formulaire avec leurs libellés, les accusés de réception et les signatures,
  sous un en-tête, un pied de page de confidentialité et la pagination. Seuls ceux qui peuvent lire l'entretien
  l'obtiennent (`/hr_appraisal_custom/document/<id>`) ; rien n'est enregistré, le document est produit à chaque
  demande. Il est dessiné avec ReportLab (`report/appraisal_pdf.py`), pas avec wkhtmltopdf : celui de l'image ne
  répète ni en-tête ni pied de page et ne numérote pas les pages. Police DejaVu Sans de l'image, Helvetica à défaut.
  Le logo est celui de la société dans Odoo : rendu en blanc quand son fond est transparent, posé sur un cartouche
  blanc sinon. Pas de migration. Répété sur la copie neutralisée de la sauvegarde du 06/12/2026, portée en 19.0.1.3.0
  par le même chemin que la production (la mise à jour apporte aussi la 19.0.1.3.1) : la commande `grep` n'affiche
  rien ; en comparant toutes les lignes de la base avant et après, aucune n'est supprimée, et seuls changent la vue
  du formulaire, la traduction des six choix de la 19.0.1.3.1, la version et la description du module, avec ce que
  laisse toute mise à jour ; le document des entretiens de la copie a été produit, y compris par le salarié
  concerné, et refusé à ce même salarié pour l'entretien d'un autre.
- `hr_appraisal_custom` 19.0.1.5.0 : la signature dit qui a accepté quoi (`models/hr_appraisal_signature.py`).
  - Chaque case de l'accusé de réception se signe depuis le compte de la personne concernée : le salarié pour la
    sienne, le responsable ou l'évaluateur de l'entretien pour l'autre. Personne ne signe pour un autre, pas même
    celui qui peut modifier l'entretien, et seul l'auteur retire sa signature (bouton « Retirer ma signature »).
    Un salarié sans compte Odoo ne peut donc pas signer dans Odoo.
  - L'entretien enregistre qui a signé et quand (« Signé par », « Signé le », repris sous la signature dans le PDF) ;
    chaque signature et chaque retrait laissent une note dans le fil de discussion.
  - Une signature couvre le contenu : dès qu'une case est signée, le contenu de l'entretien, ses lignes et cette
    case ne se modifient plus. Pour corriger, les signataires retirent leur signature. L'autre case et les boutons
    d'étape restent utilisables.
  - Un entretien clôturé ne se modifie plus du tout. Son responsable ou son évaluateur peut le ramener à l'étape
    de signature (bouton « Rouvrir », par exemple s'il a été clôturé avant que chacun ait signé) ; les signatures
    restent, donc le contenu reste figé tant qu'elles ne sont pas retirées par leurs auteurs.
  - La clôture n'exige pas les signatures : un entretien peut être clôturé sans elles, le PDF indique alors
    « Non signé ».
  - Ces règles sont appliquées par le serveur (`create`, `write`, lignes de l'entretien, fichier de la signature
    dans `ir.attachment`), quel que soit le client ; le formulaire ne fait que les refléter (champs en lecture
    seule, bandeau). Le superutilisateur n'y est pas soumis : imports et migrations continuent de fonctionner.
  - Une copie d'entretien repart en brouillon, sans accusé de réception ni signature.
  - Une signature posée avant cette version n'a pas de trace (ni « Signé par » ni « Signé le ») : elle fige quand
    même le contenu côté serveur. Pas de migration : quatre colonnes ajoutées.
  - Répété sur la copie neutralisée de la sauvegarde du 06/12/2026, portée en 19.0.1.3.0 par le même chemin que la
    production (la mise à jour apporte aussi les 19.0.1.3.1 et 19.0.1.4.0) : la commande `grep` n'affiche rien ; en
    comparant toutes les lignes de la base avant et après, aucune n'est supprimée ; s'ajoutent les champs de trace,
    les deux champs calculés du formulaire et le modèle qui verrouille les lignes ; changent la vue du formulaire,
    l'indicateur de copie des champs de l'accusé de réception et du statut, la version et la description du module,
    la traduction des six choix de la 19.0.1.3.1, avec ce que laisse toute mise à jour. Aucun entretien de la copie
    ne portait de signature. Les règles ont été rejouées sur un entretien de la copie sous les comptes des personnes
    qu'il nomme, puis dans le client web avec un compte d'essai (signer, retirer sa signature, rouvrir).
- `hr_appraisal_custom` 19.0.1.5.1 (publiée avec la 19.0.1.6.0) : les responsables lisent tous les entretiens. Les
  règles qui limitent un entretien et ses lignes (critères, buts, objectifs, compétences, besoins de formation) au
  salarié, au responsable, à l'évaluateur et au N+1 étaient globales (voir la règle ci-dessous) : les règles « All
  Appraisals » des responsables RH (Employés : Administrateur) et des responsables des entretiens (« Appraisal
  Manager ») restaient sans effet, et le menu « Tous les entretiens » ne montrait que les entretiens où l'on est
  nommé. Ces règles sont désormais rattachées au groupe des utilisateurs internes (`base.group_user`) : chaque salarié
  lit toujours les entretiens où il est nommé ; les membres des deux groupes de responsables lisent et modifient tous
  les entretiens et leurs lignes (décision du 10/12/2026). La suppression d'un entretien reste réservée aux
  responsables RH (`ir.model.access.csv`, inchangé). Les identifiants XML des règles sont conservés, y compris leur
  suffixe `_rule_global` : la mise à jour les modifie sur place. « Mes entretiens », qui partageait son action avec
  « Tous les entretiens », utilise l'action « My Appraisals », filtrée comme la règle : chacun y voit les mêmes
  entretiens qu'avant. « Tous les entretiens » s'affiche aussi aux responsables des entretiens. Pas de migration.
  Répété sur la copie neutralisée de la sauvegarde du 06/12/2026, portée en 19.0.1.5.0 par le même chemin que la
  production : la commande `grep` n'affiche rien ; en comparant toutes les lignes de la base avant et après, aucune
  n'est supprimée ; changent les six règles (nom, plus globales, rattachées à `base.group_user`), le menu « Mes
  entretiens » (action), les groupes du menu « Tous les entretiens », le domaine de l'action « My Appraisals », la
  version et la description du module, avec ce que laisse toute mise à jour ; les règles, droits, menus et actions du
  module sont identiques à ceux d'une installation neuve ; aucun utilisateur interne hors des deux groupes ne lit un
  entretien de plus ou de moins, les responsables RH lisent tous les entretiens de la copie et toutes leurs lignes, et
  « Mes entretiens » liste à chacun les mêmes entretiens qu'avant.
- `hr_appraisal_custom` 19.0.1.6.0 : l'onglet « Performance globale » de l'entretien d'appréciation disait deux fois
  la même chose. Il garde une note (« Note globale », champ `overall_rating`) et un commentaire (« Commentaire sur la
  performance globale ») ; « Appréciation de la performance globale » (`global_performance`) et « Notes sur la
  performance globale » (`global_performance_notes`) disparaissent. « Score global » devient « Moyenne des
  critères » : la moyenne des notes de l'onglet « Critères » (la note du responsable, à défaut celle du salarié),
  pondérée par leur poids ; un critère sans note n'est plus compté comme un zéro.
  - La migration (`migrations/19.0.1.6.0/post-merge-overall-performance.py`) reporte avant la suppression des
    colonnes : un entretien sans note globale reçoit le niveau de son ancienne appréciation ; si les deux étaient
    remplies et diffèrent, la note globale garde sa valeur et une note du fil de discussion de l'entretien cite
    l'autre, dans la langue du responsable (à défaut du salarié, puis de la société) ; les notes s'ajoutent au
    commentaire après une ligne vide, sauf s'il dit déjà la même chose. Elle recalcule ensuite la moyenne des
    critères de chaque entretien et la dernière note d'entretien des salariés. Le journal cite les entretiens
    concernés.
  - Lignes « Deleting » attendues : les deux champs retirés (`ir.model.fields`) et les cinq choix de l'ancienne
    appréciation (`ir.model.fields.selection`) ; Odoo supprime alors les deux colonnes.
  - Le libellé reformulé suit la règle des traductions ci-dessous (`migrations/19.0.1.6.0/pre-forget-reworded-label.py`).
  - Répété sur la copie neutralisée de la sauvegarde du 06/12/2026, portée en 19.0.1.5.0 par le même chemin que la
    production, après y avoir ajouté avec des valeurs inventées les cas qu'elle ne contenait pas (deux notes qui
    diffèrent, des notes à côté d'un commentaire) : seules les sept lignes attendues sont supprimées ; chaque valeur
    se retrouve dans le champ gardé ou dans la note du fil, en français ; pour chaque liste du module, `fields_get`
    avec `lang='fr_FR'` rend les mêmes choix que sans langue.
  - La release qui porte les 19.0.1.5.1 et 19.0.1.6.0 a été répétée en une fois sur la même copie, avec les mêmes
    cas inventés, depuis la 19.0.1.5.0 et directement depuis la 19.0.1.3.0 : par les deux chemins, la mise à jour se
    termine sans erreur, avec les sept lignes « Deleting » attendues et rien d'autre de supprimé ; s'y ajoutent les
    changements de la 19.0.1.5.1 (six règles, un menu, une action) ; les responsables RH lisent tous les entretiens
    de la copie, et aucun autre utilisateur interne ne lit un entretien où il n'est pas nommé.
- `project_task_gantt` 19.0.1.0.0 : diagramme de Gantt des tâches, pour l'édition Community (qui n'en a pas). Une vue
  « Gantt » s'ajoute au sélecteur de vues des tâches (tâches d'un projet, Mes tâches, Toutes les tâches) et un menu
  Projet > Gantt montre tous les projets sur un même diagramme. À gauche, la liste des tâches regroupées par projet
  (ou selon le « Regrouper par » de la recherche), les sous-tâches sous leur tâche parente ; à droite, une barre par
  tâche, de sa date de début à son échéance, avec son avancement. Les barres se déplacent et s'étirent à la souris,
  une tâche sans dates se planifie en cliquant ou en glissant sur sa ligne, les dépendances se dessinent d'une barre
  à l'autre et se suppriment d'un clic sur leur flèche, les jalons du projet sont des losanges déplaçables. Quatre
  niveaux de zoom, week-ends et jours fériés grisés, repère sur aujourd'hui, bouton « Annuler » après chaque
  changement de dates.
  - Nouveau champ des tâches : « Date de début » (`planned_date_begin`), affiché dans le formulaire au-dessus de
    l'échéance. Une date de début postérieure à l'échéance est refusée. Désinstaller le module supprime ce champ et
    les dates saisies.
  - À l'installation, le module active les dépendances entre tâches et les jalons sur tous les projets existants
    (les deux cases de l'onglet Paramètres de chaque projet) : sans elles, pas de flèches ni de losanges.
  - Option « Décaler les tâches dépendantes » (activée par défaut, mémorisée par navigateur) : quand une tâche finit
    plus tard, les tâches qui l'attendent et commencent avant sa fin sont repoussées au jour ouvré suivant, avec
    leur durée, et ainsi de suite le long de la chaîne. Une tâche n'est jamais avancée ; les tâches terminées,
    annulées ou sans dates ne bougent pas.
  - Le diagramme planifie au jour, dans le fuseau de l'utilisateur. Une date posée sur le diagramme garde l'heure
    que le champ avait déjà ; un champ vide reçoit 8 h pour le début et 18 h pour l'échéance.
  - Le module n'écrit rien dans les enregistrements du module `project` : la vue est rattachée aux actions par ses
    propres lignes `ir.actions.act_window.view`, qui disparaissent avec lui.
  - Première installation, après `git pull` et `scripts/run_prod.sh` (qui n'installent pas un nouveau module) :
    `docker compose exec odoo odoo module install project_task_gantt`, puis `scripts/run_prod.sh restart`.
  - Tests : `--test-tags /project_task_gantt`. Le parcours dans le navigateur (`tests/test_task_gantt_tour.py`)
    demande Chromium et `python3-websocket`, absents de l'image de production ; sans eux Odoo le saute sans erreur.
- `project_requirement_map` 19.0.1.1.0 : carte des besoins entre projets et équipes, sans axe de temps. Menu
  Projet > Besoins > Carte des besoins, et une icône de plus dans le sélecteur de vues de l'écran Projets. Une grande
  bulle par équipe (un département), y compris les équipes vides, et une zone « Sans équipe » ; à l'intérieur, une
  bulle par projet, dont la taille suit le nombre de tâches ouvertes (ou de toutes les tâches). Une flèche part du
  projet qui exprime un besoin et pointe vers le projet qui doit y répondre ; plusieurs besoins entre les deux mêmes
  projets donnent une seule flèche, plus épaisse, avec leur nombre. Une flèche se tire à la souris depuis la poignée
  d'une bulle (la fiche du nouveau besoin s'ouvre, pré-remplie), un projet change d'équipe en glissant sa bulle (avec
  un bouton « Annuler »), un clic sur une bulle, une équipe ou une flèche met ses besoins en valeur et les liste à
  droite. Le niveau « Équipes » replie les projets et cumule les flèches d'équipe à équipe. Les bulles se rangent
  toutes seules ; la molette zoome, glisser le fond déplace la carte.
  - Nouveau champ des projets : « Équipe » (`department_id`, un département du module Employés), vide à
    l'installation : tous les projets commencent dans « Sans équipe ». Le champ est aussi dans le formulaire, la liste
    et la recherche des projets.
  - Nouveau modèle `project.requirement`, la fiche « besoin » : intitulé, description, projet demandeur, projet
    sollicité (différent du premier), état (À traiter, En cours, Satisfait) et tâches qui y répondent. Menu
    Projet > Besoins > Tous les besoins (liste, kanban par état). Une tâche affiche les besoins auxquels elle répond.
  - Droits : tout utilisateur du module Projet crée, modifie et supprime des besoins ; un besoin n'est visible que
    si ses deux projets le sont. Changer l'équipe d'un projet revient à modifier le projet : Odoo le réserve aux
    administrateurs du module Projet, les autres voient la carte sans pouvoir déplacer les bulles.
  - Disposition des équipes (depuis la 19.0.1.1.0) : tant que personne n'y touche, la carte range les équipes toute
    seule. Un administrateur du module Projet peut les placer lui-même avec le bouton « Organiser » : il glisse les
    bulles des équipes, puis « Enregistrer » fait de cette disposition celle de tous les utilisateurs, aux deux
    niveaux (Projets et Équipes) ; « Placement automatique » puis « Enregistrer » rend la main à la carte. Les
    projets restent rangés automatiquement dans leur équipe. Une équipe créée ensuite, sans place, se met à
    droite des autres ; si des équipes ont grossi au point de se toucher, la carte les écarte toutes ensemble sans
    changer le dessin. La disposition est gardée dans le paramètre système `project_requirement_map.team_layout`
    (`{"d<id du département>": [x, y], "none": [x, y]}`), écrit par `requirement_map_save_layout`, qui refuse tout
    autre utilisateur ; supprimer ce paramètre revient au placement automatique.
  - Le module n'écrit rien dans les enregistrements du module `project` : la carte est rattachée aux actions par ses
    propres lignes `ir.actions.act_window.view`. L'action de l'écran Projets n'en avait aucune : le module y pose
    aussi une ligne kanban et une ligne liste, avant la sienne, pour que l'écran s'ouvre toujours sur le kanban.
  - Désinstaller le module supprime le champ « Équipe » et toutes les fiches de besoins.
  - Première installation, après `git pull` et `scripts/run_prod.sh` :
    `docker compose exec odoo odoo module install project_requirement_map`, puis `scripts/run_prod.sh restart`.
    Les versions suivantes sont des mises à jour ordinaires : `git pull` puis `scripts/run_prod.sh` suffisent.
  - Tests : `--test-tags /project_requirement_map`. Le parcours dans le navigateur
    (`tests/test_requirement_map_tour.py`) demande Chromium, comme celui du Gantt.
- Une règle d'accès globale (sans groupe) s'applique à tous les utilisateurs, administrateurs et responsables
  compris ; Odoo n'y ajoute les règles des groupes de l'utilisateur que par un OU, qui ne peut pas l'élargir. Pour
  qu'un groupe voie plus que les autres, la restriction doit être une règle de groupe, rattachée à `base.group_user`,
  et l'accès élargi une règle du groupe concerné.
- Un choix retiré d'une liste doit aussi quitter la base. Dès que l'utilisateur a une langue, Odoo construit la liste
  à partir des choix décrits en base (`ir.model.fields.selection`), pas à partir du code : un choix conservé par le
  marqueur `noupdate` reste proposé, et Odoo refuse l'enregistrement qui le porte. Quand une version retire un choix,
  sa migration reporte d'abord les enregistrements concernés sur le choix qui le remplace ; Odoo supprime ensuite sa
  description, et la ligne « Deleting ir.model.fields.selection… » du journal est alors attendue. Contrôle à faire
  pendant la répétition : pour chaque liste du module, `fields_get` avec `lang='fr_FR'` rend les mêmes choix que sans
  langue.
- Traduction française de `hr_appraisal_custom` : `addons/hr_appraisal_custom/i18n/fr.po`. Un test échoue si un
  libellé du module n'y est pas traduit. Liste des libellés à traduire :
  `docker compose exec odoo odoo i18n export -d database -o /tmp/hr_appraisal_custom.pot hr_appraisal_custom`.
  Odoo ne garde qu'une traduction par libellé anglais : deux notions qui se traduisent différemment doivent porter
  deux libellés anglais différents.
- Cet export ne liste pas tout ce que l'écran affiche. Il laisse de côté les choix des listes qu'un modèle du module
  hérite d'un autre module (ceux des activités d'Odoo, rangés sous des identifiants `mail.selection__<modèle>__…` que
  la traduction de `mail` ne connaît que pour les modèles standard) et les libellés qui n'ont qu'un caractère
  alphanumérique (« 0% »). Ces entrées se tiennent à la main dans `fr.po`, avec l'identifiant XML du choix. Un second
  test échoue dès qu'un choix d'une liste du module s'affiche sans la traduction que le fichier donne à son libellé.
- Un libellé que le code Python traduit avec `_()` doit porter, dans `fr.po`, la mention `odoo-python` et une
  occurrence `code:` : sans elles, la traduction n'est pas chargée pour le code, même si le même libellé est traduit
  pour une vue. Ne pas appeler `_()` dans une liste en compréhension : avec le Python de l'image, la traduction n'y
  retrouve pas la langue de l'utilisateur et rend le texte anglais.
  De même, ne pas nommer `user` une variable locale qui n'est pas un utilisateur dans une fonction qui appelle
  `_()` : la traduction la lit pour trouver la langue.
- Le client web n'enregistre pas la valeur d'un champ en lecture seule au moment de la sauvegarde. Une condition
  `readonly` ne doit donc pas dépendre d'une valeur que l'utilisateur vient de saisir dans le même formulaire (une
  signature en cours de dessin, par exemple) : les champs remplis juste avant seraient perdus sans message.
- Ne pas donner de docstring à une classe qui étend un modèle existant (`_inherit`) : Odoo l'enregistre comme
  description du modèle (`ir_model.info`).
- Reformuler le libellé ou l'aide d'un champ demande une migration. Une mise à jour remplace le texte anglais en
  base, mais garde la traduction que la base possède déjà : elle ne charge du fichier de traduction que celles qui
  manquent, et l'ancienne phrase française resterait affichée. La migration retire les traductions du texte
  reformulé, et la mise à jour charge alors les nouvelles (exemple :
  `migrations/19.0.1.3.0/pre-forget-reworded-help.py`). Les textes des vues et les messages du code n'en ont pas
  besoin : ils suivent le fichier de traduction. Contrôle à faire pendant la répétition : lire le texte reformulé
  avec `lang='fr_FR'` après la mise à jour.
- Si PostgreSQL est redémarré seul, relancer Odoo (`scripts/run_prod.sh restart`) : les actions planifiées d'Odoo ne
  survivent pas à une coupure de la base. `docker compose` le fait de lui-même quand c'est lui qui relance `db`.
- Les journaux des conteneurs sont limités à 5 fichiers de 20 Mo.

## Installation d'origine, conservée pour un retour arrière

La machine d'origine garde l'ancienne installation, arrêtée et désactivée : paquet Debian `odoo` (service `odoo`),
PostgreSQL 18 local avec la base telle qu'elle était à la bascule (démarrage passé en manuel dans
`/etc/postgresql/18/main/start.conf`), service `odoo-https-redirect`. Pour y revenir :

```
scripts/run_prod.sh stop
systemctl start postgresql@18-main && systemctl start odoo-https-redirect odoo
rm /etc/odoo-backup.conf        # la sauvegarde automatique repasse en mode local
```

Les saisies faites sous Docker depuis la bascule seraient perdues : les reporter d'abord par une sauvegarde puis une
restauration dans l'ancienne base. Une fois la version Docker éprouvée, l'ancienne installation peut être supprimée
pour libérer plus de 1 Go.

## Limites connues

- Le wkhtmltopdf de Debian n'a pas le Qt modifié : les PDF n'ont ni en-tête ni pied de page répétés. C'était déjà le
  cas avant Docker.
- Douze images de badges et de rangs (module Gamification) manquaient dans le filestore d'origine, donc dans les
  sauvegardes.
- La seconde base `odoo` de l'installation d'origine, jamais utilisée, n'a pas été migrée.
