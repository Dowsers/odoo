#!/bin/bash
# Lance Odoo en production sous Docker.
#
# Usage : scripts/run_prod.sh [commande]
#   start    (défaut) met la production au niveau des sources puis la démarre : construit l'image si
#            elle manque ou si les sources ont changé (git pull, modification locale), met à jour
#            les modules dont la version du code dépasse celle de la base (sauf ceux de
#            docker/upgrade_exclude.txt), démarre PostgreSQL, Odoo et la redirection, attend
#            qu'Odoo réponde, puis publie l'adresse HTTPS par Tailscale
#   stop     arrête les conteneurs ; les données restent dans les volumes
#   restart  redémarre Odoo
#   update   comme start, mais reconstruit toujours l'image
#   status   état des conteneurs et de la publication HTTPS
#   logs     journal d'Odoo en continu (Ctrl+C pour quitter)
#
# Déployer une nouvelle version : git pull, puis scripts/run_prod.sh.
# Réglages et mots de passe : fichier .env à la racine du dépôt (voir .env.example).
# Après un redémarrage de la machine, Docker relance seul les conteneurs.
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")/.."

die() { echo "ERREUR : $*" >&2; exit 1; }
command -v docker > /dev/null || die "Docker n'est pas installé."
docker compose version > /dev/null 2>&1 || die "Le plugin « docker compose » n'est pas installé."
[ -f .env ] || die "Fichier .env absent : copier .env.example vers .env et remplacer les valeurs."

# Valeur d'un réglage du fichier .env
env_value() { sed -n "s/^$1=//p" .env | tail -1 | tr -d "\"'"; }

https_url() { env_value HTTPS_URL; }

publish_https() {
    if command -v tailscale > /dev/null; then
        docker/tailscale_https.sh > /dev/null
        echo "Odoo est publié sur $(https_url)"
    else
        echo "Tailscale n'est pas installé : Odoo répond seulement sur http://127.0.0.1:8069 de cette machine."
    fi
}

IMAGE=odoowsers/odoo:19.0
REVISION_LABEL=org.opencontainers.image.revision
EXCLUDE_FILE=docker/upgrade_exclude.txt

# Empreinte des sources : le commit, suivi d'une empreinte des modifications locales s'il y en a.
# Vide quand les sources ne sont pas un dépôt git lisible.
source_revision() {
    command -v git > /dev/null || return 0
    git rev-parse --is-inside-work-tree > /dev/null 2>&1 || return 0
    local revision
    revision="$(git rev-parse HEAD)"
    if [ -n "$(git status --porcelain)" ]; then
        revision="$revision+$({ git diff --binary HEAD; git ls-files --others --exclude-standard -z | xargs -0 -r sha1sum; } \
            | sha1sum | cut -c1-12)"
    fi
    echo "$revision"
}

# Empreinte des sources dont l'image a été construite (étiquette posée par docker-compose.yml).
image_revision() { docker image inspect --format "{{ index .Config.Labels \"$REVISION_LABEL\" }}" "$IMAGE" 2> /dev/null || true; }

# Construit l'image si elle manque, si elle ne vient pas des sources présentes, ou sur demande.
build_image() {
    local revision
    revision="$(source_revision)"
    if [ "${1:-}" != build ] && docker image inspect "$IMAGE" > /dev/null 2>&1; then
        if [ -z "$revision" ]; then
            echo "Sources sans dépôt git lisible : l'image n'est reconstruite que par « scripts/run_prod.sh update »."
            return 0
        fi
        [ "$(image_revision)" != "$revision" ] || return 0
        echo "Les sources ont changé : reconstruction de l'image."
    fi
    SOURCE_REVISION="$revision" docker compose build
}

database_exists() {
    local name
    name="$(env_value DB_NAME)"
    [ -n "$(docker compose exec -T db psql -U odoo -d postgres -Atc \
        "SELECT 1 FROM pg_database WHERE datname = '${name:-database}'")" ]
}

# Modules installés dont la version du code dépasse celle de la base (le filtre de
# « odoo module upgrade --outdated »), lus avec le code de l'image.
outdated_modules() {
    local output
    output="$(docker compose run --rm --no-deps -T odoo odoo shell --no-http 2> "$1" <<'PY'
from odoo.tools import parse_version
modules = env['ir.module.module'].search([('state', '=', 'installed')])
print('OUTDATED', ' '.join(modules.filtered(
    lambda module: parse_version(module.installed_version) > parse_version(module.latest_version)).mapped('name')))
PY
    )" || return 1
    grep -q '^OUTDATED' <<< "$output" || return 1
    sed -n 's/^OUTDATED *//p' <<< "$output"
}

# Modules que le script ne met pas à jour : un nom par ligne de $EXCLUDE_FILE, « # » ouvre un commentaire.
excluded_modules() {
    [ -f "$EXCLUDE_FILE" ] || return 0
    sed -e 's/#.*//' -e 's/[[:space:]]//g' -e '/^$/d' "$EXCLUDE_FILE"
}

# Met à jour les modules dont le code a changé de version, sauf ceux de $EXCLUDE_FILE. Odoo est arrêté pendant la mise à jour :
# l'ancien code ne doit pas servir une base à jour, ni le nouveau une base qui ne l'est pas encore.
upgrade_outdated_modules() {
    local log outdated excluded module left="" wanted=""
    if ! database_exists; then
        echo "Pas encore de base : aucun module à mettre à jour."
        return 0
    fi
    log="$(mktemp --tmpdir odoo-module-upgrade-XXXXXX.log)"
    if ! outdated="$(outdated_modules "$log")"; then
        tail -n 20 "$log" >&2
        die "impossible de lire la version des modules (journal : $log)."
    fi
    excluded="$(excluded_modules)"
    for module in $outdated; do
        if grep -qxF "$module" <<< "$excluded"; then left="$left $module"; else wanted="$wanted $module"; fi
    done
    [ -z "$left" ] || echo "Modules en retard laissés tels quels ($EXCLUDE_FILE) :$left"
    outdated="${wanted# }"
    if [ -z "$outdated" ]; then
        rm -f "$log"
        return 0
    fi
    echo "Modules à mettre à jour : $outdated"
    docker compose stop odoo
    # shellcheck disable=SC2086  # un argument par module
    if ! docker compose run --rm --no-deps -T odoo odoo module upgrade $outdated > "$log" 2>&1; then
        UPGRADE_FAILED="$log"
        return 0
    fi
    # Odoo supprime les enregistrements que le module ne déclare plus : voir docker/README.md.
    if grep -E 'Deleting | ERROR | CRITICAL ' "$log"; then
        echo "ATTENTION : la mise à jour a supprimé des enregistrements ou signalé des erreurs (lignes ci-dessus)."
    fi
    echo "Modules mis à jour. Journal : $log"
}

start() {
    docker compose config -q
    build_image "${1:-}"
    docker compose up -d --wait db
    UPGRADE_FAILED=""
    upgrade_outdated_modules
    if ! docker compose up -d --wait; then
        docker compose ps
        docker compose logs --tail 30 odoo
        die "Odoo n'a pas démarré correctement : voir le journal ci-dessus."
    fi
    publish_https
    docker compose ps --format 'table {{.Service}}\t{{.Status}}'
    if [ -n "$UPGRADE_FAILED" ]; then
        tail -n 30 "$UPGRADE_FAILED" >&2
        die "la mise à jour des modules a échoué (journal : $UPGRADE_FAILED). Odoo est relancé avec le nouveau code, sur une base qui n'est pas à jour."
    fi
}

case "${1:-start}" in
    start) start ;;
    update) start build ;;
    stop) docker compose stop ;;
    restart) docker compose restart odoo && docker compose up -d --wait odoo ;;
    status)
        docker compose ps --format 'table {{.Service}}\t{{.Status}}\t{{.Ports}}'
        if command -v tailscale > /dev/null; then tailscale serve status; fi
        ;;
    logs) docker compose logs -f --tail 100 odoo ;;
    -h|--help|help) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//' ;;
    *) die "commande inconnue : $1 (start, stop, restart, update, status, logs)" ;;
esac
