#!/bin/bash
# Tests de scripts/run_prod.sh, sans Docker ni Odoo : le script est lancé dans un dossier temporaire
# où « docker », « git » et « tailscale » sont de fausses commandes. Elles notent leurs appels et
# répondent d'après les fichiers du dossier temporaire :
#   git-head          commit des sources (absent : pas de dépôt git)
#   git-changes       modifications locales non commitées
#   image-revision    empreinte des sources dont l'image a été construite (absent : pas d'image)
#   database          présent : la base existe
#   outdated          modules dont la version du code dépasse celle de la base
#   upgrade-output    ce qu'affiche la mise à jour des modules
#   upgrade-fails     présent : la mise à jour des modules échoue
#
# Usage : scripts/tests/test_run_prod.sh
set -uo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
FAILED=0
COUNT=0

new_sandbox() {
    SANDBOX="$(mktemp -d)"
    mkdir -p "$SANDBOX/repo/scripts" "$SANDBOX/repo/docker" "$SANDBOX/bin"
    cp "$ROOT/scripts/run_prod.sh" "$SANDBOX/repo/scripts/"
    cp "$ROOT/docker/tailscale_https.sh" "$SANDBOX/repo/docker/"
    printf 'POSTGRES_PASSWORD=x\nODOO_ADMIN_PASSWD=x\nHTTPS_URL=https://odoo.example.test\n' > "$SANDBOX/repo/.env"
    echo 1111111111111111111111111111111111111111 > "$SANDBOX/git-head"
    : > "$SANDBOX/git-changes"
    : > "$SANDBOX/outdated"
    : > "$SANDBOX/calls"
    touch "$SANDBOX/database"

    cat > "$SANDBOX/bin/docker" <<'FAKE'
#!/bin/bash
echo "docker $*" >> "$SANDBOX/calls"
case "$*" in
    "image inspect"*)
        [ -f "$SANDBOX/image-revision" ] || exit 1
        case "$*" in *--format*) cat "$SANDBOX/image-revision" ;; esac
        ;;
    "compose build"*)
        echo "${SOURCE_REVISION:-}" > "$SANDBOX/image-revision"
        ;;
    *"psql "*)
        if [ -f "$SANDBOX/database" ]; then echo 1; fi
        ;;
    *"odoo shell"*)
        cat > /dev/null
        echo "OUTDATED $(cat "$SANDBOX/outdated")"
        ;;
    *"odoo module upgrade"*)
        if [ -f "$SANDBOX/upgrade-output" ]; then cat "$SANDBOX/upgrade-output"; fi
        if [ -f "$SANDBOX/upgrade-fails" ]; then exit 1; fi
        : > "$SANDBOX/outdated"
        ;;
esac
exit 0
FAKE

    cat > "$SANDBOX/bin/git" <<'FAKE'
#!/bin/bash
[ -f "$SANDBOX/git-head" ] || exit 128
case "$*" in
    "rev-parse --is-inside-work-tree") echo true ;;
    "rev-parse HEAD") cat "$SANDBOX/git-head" ;;
    status*|diff*) cat "$SANDBOX/git-changes" ;;
esac
exit 0
FAKE

    cat > "$SANDBOX/bin/tailscale" <<'FAKE'
#!/bin/bash
echo "tailscale $*" >> "$SANDBOX/calls"
FAKE
    chmod +x "$SANDBOX/bin/docker" "$SANDBOX/bin/git" "$SANDBOX/bin/tailscale"
}

# Lance le script dans le dossier temporaire ; sortie dans $SANDBOX/output, code dans $STATUS.
run_prod() {
    : > "$SANDBOX/calls"
    SANDBOX="$SANDBOX" TMPDIR="$SANDBOX" PATH="$SANDBOX/bin:$PATH" "$SANDBOX/repo/scripts/run_prod.sh" "$@" \
        > "$SANDBOX/output" 2>&1
    STATUS=$?
}

fail() {
    TEST_FAILED=1
    echo "ÉCHEC  $CURRENT : $1"
    sed 's/^/         | /' "$SANDBOX/calls" "$SANDBOX/output"
}

called() { grep -qE -- "$1" "$SANDBOX/calls"; }
assert_called() { called "$1" || fail "appel attendu : $1"; }
assert_not_called() { ! called "$1" || fail "appel inattendu : $1"; }
assert_output() { grep -qE -- "$1" "$SANDBOX/output" || fail "message attendu : $1"; }
assert_status() { [ "$STATUS" -eq "$1" ] || fail "code de sortie $STATUS, attendu $1"; }
# Le premier appel a lieu avant le second.
assert_order() {
    local first second
    first="$(grep -nE -- "$1" "$SANDBOX/calls" | head -1 | cut -d: -f1)"
    second="$(grep -nE -- "$2" "$SANDBOX/calls" | tail -1 | cut -d: -f1)"
    [ -n "$first" ] && [ -n "$second" ] && [ "$first" -lt "$second" ] || fail "ordre attendu : « $1 » avant « $2 »"
}

run_test() {
    CURRENT="$1"
    COUNT=$((COUNT + 1))
    TEST_FAILED=0
    new_sandbox
    "$1"
    FAILED=$((FAILED + TEST_FAILED))
    rm -rf "$SANDBOX"
}

test_first_start_builds_the_image() {
    run_prod
    assert_status 0
    assert_called '^docker compose build'
    assert_called '^docker compose up -d --wait$'
    assert_called '^tailscale serve'
    [ "$(cat "$SANDBOX/image-revision")" = 1111111111111111111111111111111111111111 ] \
        || fail "l'image doit porter le commit des sources"
}

test_same_sources_do_not_rebuild() {
    run_prod
    run_prod
    assert_status 0
    assert_not_called '^docker compose build'
    assert_called '^docker compose up -d --wait$'
}

test_pulled_sources_rebuild_the_image() {
    run_prod
    echo 2222222222222222222222222222222222222222 > "$SANDBOX/git-head"    # git pull
    run_prod
    assert_status 0
    assert_called '^docker compose build'
    assert_order '^docker compose build' '^docker compose up -d --wait$'
    [ "$(cat "$SANDBOX/image-revision")" = 2222222222222222222222222222222222222222 ] \
        || fail "l'image doit porter le nouveau commit"
}

test_image_built_by_hand_is_rebuilt() {
    echo > "$SANDBOX/image-revision"    # image construite sans empreinte : « docker compose build »
    run_prod
    assert_called '^docker compose build'
}

test_local_changes_rebuild_once() {
    run_prod
    echo ' M addons/some_module/models/some_model.py' > "$SANDBOX/git-changes"
    run_prod
    assert_called '^docker compose build'
    run_prod
    assert_not_called '^docker compose build'
    echo ' M addons/some_module/views/some_view.xml' > "$SANDBOX/git-changes"
    run_prod
    assert_called '^docker compose build'
}

test_update_always_rebuilds() {
    run_prod
    run_prod update
    assert_status 0
    assert_called '^docker compose build'
}

test_without_git_the_image_is_built_only_when_missing() {
    rm "$SANDBOX/git-head"
    run_prod
    assert_status 0
    assert_called '^docker compose build'
    run_prod
    assert_status 0
    assert_not_called '^docker compose build'
    assert_output 'update'
}

test_outdated_modules_are_upgraded_while_odoo_is_stopped() {
    run_prod
    echo 'some_module other_module' > "$SANDBOX/outdated"
    run_prod
    assert_status 0
    assert_output 'some_module other_module'
    assert_called '^docker compose stop odoo$'
    assert_called 'odoo module upgrade some_module other_module$'
    assert_order '^docker compose stop odoo$' 'odoo module upgrade'
    assert_order 'odoo module upgrade' '^docker compose up -d --wait$'
}

test_nothing_outdated_leaves_odoo_running() {
    run_prod
    run_prod
    assert_status 0
    assert_not_called '^docker compose stop'
    assert_not_called 'odoo module upgrade'
}

test_failed_upgrade_restarts_odoo_and_reports_the_failure() {
    run_prod
    echo 'some_module' > "$SANDBOX/outdated"
    echo 'ParseError: while parsing some_view.xml' > "$SANDBOX/upgrade-output"
    touch "$SANDBOX/upgrade-fails"
    run_prod
    [ "$STATUS" -ne 0 ] || fail "le script doit échouer quand la mise à jour échoue"
    assert_output 'ParseError'
    assert_order 'odoo module upgrade' '^docker compose up -d --wait$'
}

test_records_deleted_by_the_upgrade_are_reported() {
    run_prod
    echo 'some_module' > "$SANDBOX/outdated"
    printf '%s\n' '2026-01-01 INFO db odoo.modules.loading: loading some_module' \
        '2026-01-01 INFO db odoo.addons.base.models.ir_model: Deleting 12@ir.ui.menu (some_module.some_menu) ' \
        > "$SANDBOX/upgrade-output"
    run_prod
    assert_status 0
    assert_output 'Deleting 12@ir.ui.menu'
}

test_excluded_modules_are_left_outdated() {
    printf '%s\n' '# modules laissés en retard' '' 'some_module   # raison' > "$SANDBOX/repo/docker/upgrade_exclude.txt"
    run_prod
    echo 'some_module other_module' > "$SANDBOX/outdated"
    run_prod
    assert_status 0
    assert_called 'odoo module upgrade other_module$'
    assert_output 'upgrade_exclude.txt.* some_module$'
}

test_only_excluded_modules_outdated_leaves_odoo_running() {
    echo 'some_module' > "$SANDBOX/repo/docker/upgrade_exclude.txt"
    run_prod
    echo 'some_module' > "$SANDBOX/outdated"
    run_prod
    assert_status 0
    assert_not_called '^docker compose stop'
    assert_not_called 'odoo module upgrade'
    assert_output 'upgrade_exclude.txt.* some_module$'
}

test_no_database_yet_skips_the_upgrade() {
    rm "$SANDBOX/database"
    echo 'some_module' > "$SANDBOX/outdated"
    run_prod
    assert_status 0
    assert_not_called 'odoo shell'
    assert_not_called 'odoo module upgrade'
    assert_called '^docker compose up -d --wait$'
}

for name in $(declare -F | sed -n 's/^declare -f \(test_.*\)$/\1/p'); do
    run_test "$name"
done
echo "$COUNT tests, $FAILED en échec"
[ "$FAILED" -eq 0 ]
