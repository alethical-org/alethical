#!/usr/bin/env bash
# Only ask for Ubuntu packages that the named collector actually uses.
set -euo pipefail

case "${1:?source job required}" in
    campaign-money|campaign-release|campaign-rechecks|campaign-discovery|campaign-completion|\
    filing-dates|filing-dates-recent|notices|notice-amendments|statement-amendments|\
    refunds|donor-proof-preparation|candidates|maps|maps-discovery|zip|lobbying|lobbying-discovery|\
    sessions|source-clearing)
        exit 0
        ;;
    bills-*|votes|roster|roster-discovery|election-results)
        if pdftotext -v &>/dev/null && pdftoppm -v &>/dev/null; then exit 0; fi
        packages=(poppler-utils)
        ;;
    *)
        # FCC and any new collector keep the full tool set by default.
        if pdftotext -v &>/dev/null && pdftoppm -v &>/dev/null && tesseract --version &>/dev/null; then
            exit 0
        fi
        packages=(poppler-utils tesseract-ocr)
        ;;
esac

# A runner can have unrelated vendor feeds. Read only its signed Ubuntu
# sources for both steps. Never change machine settings or ignore a failure.
ubuntu=(
    -o Dir::Etc::sourcelist=/etc/apt/sources.list.d/ubuntu.sources
    -o Dir::Etc::sourceparts=-
    -o Acquire::Retries=2
)
sudo apt-get "${ubuntu[@]}" update --error-on=any
sudo apt-get "${ubuntu[@]}" install --no-install-recommends -y "${packages[@]}"
