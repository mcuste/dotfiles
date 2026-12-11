source "$HOME/.config/shell/common.fish"
status is-interactive; or return

set -g fish_greeting
fish_config theme choose CatppuccinMocha

if type -q starship
    starship init fish | source
end
if type -q fzf
    fzf --fish | source
end
if type -q zoxide
    zoxide init fish | source
end
