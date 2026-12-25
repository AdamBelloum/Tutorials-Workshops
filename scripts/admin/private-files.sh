#!/usr/bin/env bash
# Back up the private files that Git ignores to a private repository, and put
# them back after a crash or on a new machine. Called from the administrator menu.
#
# Passwords, inventories, settings and SSH keys are stored as one encrypted file
# per machine: private-files/<machine>.enc. Exams are copied by copy-files.sh of
# the private repository, if it has one. Student work is never stored.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"
PRIVATE_NAME="Tutorials-Workshops-assessments"
PRIVATE_REPO="${DIGITAFRICA_ASSESSMENTS_REPO:-$(dirname "${REPO_ROOT}")/${PRIVATE_NAME}}"
PASSWORD_FILE="${REPO_ROOT}/secrets/private-files.password"
MACHINE="$(hostname -s)"

# Missing files are skipped. The private repository can name more of them in
# private-files/extra-files, one per line: "repo PATH" or "home PATH".
REPO_FILES=(secrets inventories/workshop inventories/prod/hosts.ini
  inventories/prod/group_vars/all.yml scripts/workshops/workshop-release.env)
HOME_FILES=(.ssh .gitconfig .ninja_badge.ini .ninja_badge_ledger.json)

fail() { printf '[ERROR] %s\n' "$*" >&2; exit 1; }
info() { printf '[INFO] %s\n' "$*"; }
confirm() {
  local answer
  read -rp "$1 [y/N]: " answer || return 1
  [[ "${answer}" =~ ^[Yy]([Ee][Ss])?$ ]]
}

usage() {
  cat <<'USAGE'
Usage: private-files.sh [backup|restore]

Without an argument it asks whether to back up or to restore.
The private repository is the folder Tutorials-Workshops-assessments next to
this repository, or DIGITAFRICA_ASSESSMENTS_REPO.
USAGE
}

private_git() { git -C "${PRIVATE_REPO}" "$@"; }

# Find the private repository, or offer to clone it. Then get its newest version.
open_private_repository() {
  local origin address default="" code
  if [[ ! -e "${PRIVATE_REPO}/.git" ]]; then
    [[ ! -e "${PRIVATE_REPO}" ]] || fail "Not a Git repository: ${PRIVATE_REPO}"
    origin="$(git -C "${REPO_ROOT}" remote get-url origin 2>/dev/null || true)"
    if [[ "${origin}" =~ github\.com[:/]([^/]+)/ ]]; then
      default="git@github.com:${BASH_REMATCH[1]}/${PRIVATE_NAME}.git"
    fi
    info "There is no private repository on this machine yet: ${PRIVATE_REPO}"
    read -rp "Address of your private repository [${default:-none}]: " address || address=""
    address="${address:-${default}}"
    [[ -n "${address}" ]] || fail 'No address given. Nothing was done.'
    git clone -- "${address}" "${PRIVATE_REPO}" ||
      fail 'Could not clone it. Does this machine have access to it (SSH key on GitHub)?'
  fi
  PRIVATE_REPO="$(cd -- "${PRIVATE_REPO}" && pwd -P)"
  [[ "${PRIVATE_REPO}/" != "$(cd -- "${REPO_ROOT}" && pwd -P)/"* ]] ||
    fail 'The private repository must be outside this repository.'

  origin="$(private_git remote get-url origin 2>/dev/null)" ||
    fail "This repository has no remote: ${PRIVATE_REPO}"
  if [[ "${origin}" =~ github\.com[:/]([^/]+)/([^/]+)$ ]]; then
    # Without a login, GitHub shows only public repositories.
    code="$(curl -s -o /dev/null -m 10 -w '%{http_code}' \
      "https://api.github.com/repos/${BASH_REMATCH[1]}/${BASH_REMATCH[2]%.git}" || true)"
    [[ "${code}" != 200 ]] || fail "This repository is PUBLIC: ${origin}. Nothing was done."
  fi
  if private_git rev-parse -q --verify HEAD >/dev/null; then
    private_git pull -q --ff-only ||
      fail "Could not get the newest version. Look at 'git status' in ${PRIVATE_REPO}."
  fi
}

crypt() { openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass "file:${WORK}/password" "$@"; }

# Unpack an encrypted file to a folder, with the password in ${WORK}/password.
unpack() {
  rm -rf -- "$2" && mkdir -- "$2"
  crypt -d -in "$1" 2>/dev/null | tar xz -C "$2" 2>/dev/null
}

read_extra_files() {
  local kind path
  [[ -f "${PRIVATE_REPO}/private-files/extra-files" ]] || return 0
  while read -r kind path; do
    [[ -n "${kind}" && "${kind}" != \#* ]] || continue
    [[ -n "${path}" && "${path}" != /* && "/${path}/" != */../* ]] ||
      fail "extra-files: not a usable path: ${path}"
    case "${kind}" in
      repo) REPO_FILES+=("${path}") ;;
      home) HOME_FILES+=("${path}") ;;
      *) fail "extra-files: a line must start with repo or home: ${kind}" ;;
    esac
  done < "${PRIVATE_REPO}/private-files/extra-files"
}

choose_new_password() {
  local first second
  cat <<'TEXT'

Choose the password of the backup, at least 12 characters. If you already made a
backup on another machine, use the same one.
Store it in your password manager NOW: after a crash you need it, and nobody can
recover it. This machine remembers it, so you type it only once here.
TEXT
  while true; do
    read -rsp 'Password: ' first || fail 'No password given.'; printf '\n'
    read -rsp 'The same password again: ' second || fail 'No password given.'; printf '\n'
    if (( ${#first} < 12 )); then echo 'Use at least 12 characters.'
    elif [[ "${first}" != "${second}" ]]; then echo 'The passwords are different.'
    else break; fi
  done
  mkdir -p -- "$(dirname -- "${PASSWORD_FILE}")"
  printf '%s' "${first}" > "${PASSWORD_FILE}"
}

backup() {
  local item store
  open_private_repository
  read_extra_files
  [[ -s "${PASSWORD_FILE}" ]] || choose_new_password
  cp -- "${PASSWORD_FILE}" "${WORK}/password"

  mkdir -p "${WORK}/new/repo" "${WORK}/new/home"
  for item in "${REPO_FILES[@]}"; do
    [[ ! -e "${REPO_ROOT}/${item}" ]] ||
      (cd -- "${REPO_ROOT}" && cp -a --parents -- "${item}" "${WORK}/new/repo/")
  done
  for item in "${HOME_FILES[@]}"; do
    [[ ! -e "${HOME}/${item}" ]] ||
      (cd -- "${HOME}" && cp -a --parents -- "${item}" "${WORK}/new/home/")
  done

  store="${PRIVATE_REPO}/private-files/${MACHINE}.enc"
  # Encryption gives a different file each time, so compare what is inside.
  if [[ -f "${store}" ]] && unpack "${store}" "${WORK}/old" &&
     diff -rq --no-dereference "${WORK}/old" "${WORK}/new" >/dev/null 2>&1; then
    info 'Passwords and settings: no changes since the last backup.'
  else
    tar cz -C "${WORK}/new" repo home | crypt -out "${WORK}/new.enc"
    # Open it again before it replaces the old one.
    unpack "${WORK}/new.enc" "${WORK}/check" &&
      diff -rq --no-dereference "${WORK}/check" "${WORK}/new" >/dev/null ||
      fail 'The check of the new backup failed. The old backup was not changed.'
    mkdir -p "${PRIVATE_REPO}/private-files"
    mv -f -- "${WORK}/new.enc" "${store}"
    info "Passwords and settings: $(find "${WORK}/new" ! -type d | wc -l) files encrypted and checked."
  fi

  if [[ -f "${PRIVATE_REPO}/copy-files.sh" ]]; then
    bash "${PRIVATE_REPO}/copy-files.sh" save "${REPO_ROOT}" > "${WORK}/exams.log" ||
      { cat "${WORK}/exams.log"; fail 'Copying the exams failed.'; }
    grep -E '^(copied|updated) |copied or updated' "${WORK}/exams.log" | sed 's/^/  exams: /' || true
  fi

  for item in private-files workshop_assets; do
    [[ ! -e "${PRIVATE_REPO}/${item}" ]] || private_git add -- "${item}"
  done
  if private_git diff --cached --quiet; then
    info 'Nothing new to store.'
  else
    private_git diff --cached --name-status | sed 's/^/  /'
    private_git commit -q -m "Backup of ${MACHINE}, $(date +%F)" ||
      fail "Git could not commit in ${PRIVATE_REPO}. Set user.name and user.email first."
  fi
  private_git push -q -u origin HEAD ||
    fail 'The backup is on this machine only: it could not be sent to GitHub. Try again later.'
  info 'BACKUP COMPLETE: stored in your private repository.'
}

restore() {
  local store choice item target different=0 password
  local -a stores=()
  open_private_repository
  mapfile -t stores < <(find "${PRIVATE_REPO}/private-files" -maxdepth 1 -name '*.enc' 2>/dev/null | sort)
  (( ${#stores[@]} > 0 )) || fail 'The private repository has no backup yet.'

  printf '\nBackups of these machines are available:\n'
  for item in "${!stores[@]}"; do
    printf '  %d) %s   %s\n' "$((item + 1))" "$(basename "${stores[item]}" .enc)" \
      "$(private_git log -1 --format=%cs -- "${stores[item]}")"
  done
  printf '  0) Cancel\n'
  read -rp "Restore the files of which machine? [0-${#stores[@]}]: " choice || choice=0
  [[ "${choice}" =~ ^[0-9]{1,3}$ ]] && (( 10#${choice} >= 1 && 10#${choice} <= ${#stores[@]} )) ||
    { info 'Cancelled. Nothing was restored.'; return 0; }
  store="${stores[$((10#${choice} - 1))]}"

  if [[ -s "${PASSWORD_FILE}" ]]; then cp -- "${PASSWORD_FILE}" "${WORK}/password"; fi
  until [[ -s "${WORK}/password" ]] && unpack "${store}" "${WORK}/old"; do
    [[ ! -s "${WORK}/password" ]] || echo 'This password does not open the backup.'
    read -rsp 'Password of the backup (empty = cancel): ' password || password=""
    printf '\n'
    [[ -n "${password}" ]] || { info 'Cancelled. Nothing was restored.'; return 0; }
    printf '%s' "${password}" > "${WORK}/password"
  done

  while IFS= read -r -d '' item; do
    case "${item}" in
      repo/*) target="${REPO_ROOT}/${item#repo/}" ;;
      home/*) target="${HOME}/${item#home/}" ;;
      *) continue ;;
    esac
    if [[ ! -e "${target}" && ! -L "${target}" ]]; then
      mkdir -p -- "$(dirname -- "${target}")"
      cp -a -- "${WORK}/old/${item}" "${target}"
      printf '  restored   %s\n' "${target}"
    elif ! cmp -s -- "${WORK}/old/${item}" "${target}"; then
      printf '  KEPT YOURS %s (the backup is different)\n' "${target}"
      different=$((different + 1))
    fi
  done < <(cd -- "${WORK}/old" && find repo home ! -type d -print0 | sort -z)

  if [[ -f "${PRIVATE_REPO}/copy-files.sh" ]]; then
    # Exit code 1 means that it kept a file that is different.
    bash "${PRIVATE_REPO}/copy-files.sh" restore "${REPO_ROOT}" > "${WORK}/exams.log" || true
    grep -E '^DIFFERENT|copied or updated' "${WORK}/exams.log" | sed 's/^/  exams: /' || true
  fi
  (( different == 0 )) || info "${different} existing file(s) are different and were not changed."
  info 'RESTORE COMPLETE. Files that already existed were not overwritten.'
}

[[ $# -le 1 ]] || { usage >&2; exit 2; }
case "${1:-}" in
  ''|backup|restore) ;;
  -h|--help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac
for program in git openssl curl tar; do
  command -v "${program}" >/dev/null || fail "Not installed: ${program}"
done
umask 077
WORK="$(mktemp -d)"
trap 'rm -rf -- "${WORK}"' EXIT
trap 'exit 130' INT TERM HUP

case "${1:-}" in
  backup) backup ;;
  restore) restore ;;
  *)
    if confirm 'Back up the private files of this machine to your private repository?'; then
      backup
    elif confirm 'Restore private files from your private repository to this machine?'; then
      restore
    else
      info 'Nothing was done.'
    fi ;;
esac
