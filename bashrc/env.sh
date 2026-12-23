# User-only environment. Keep the original .bashrc and PATH entries.
case ":$PATH:" in
    *":$HOME/.local/share/server-init/bin:"*) ;;
    *) export PATH="$HOME/.local/share/server-init/bin:$PATH" ;;
esac

gpu_proxy_on() {
    . "$HOME/.local/share/server-init/proxy.sh"
}

gpu_proxy_off() {
    unset http_proxy HTTP_PROXY https_proxy HTTPS_PROXY all_proxy ALL_PROXY
}

gpu_proxy_on
