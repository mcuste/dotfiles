# Non-interactive login shells do not read .zshrc.
[[ -o interactive ]] || . "$HOME/.config/shell/common.sh"
