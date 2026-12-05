# Source after loading the selected stack's .env.
stand_enabled() {
    local value=${1:-false}
    case "${value,,}" in
        1|on|t|true|y|yes) return 0 ;;
        *) return 1 ;;
    esac
}

stand_check_backend_deploy() {
    local service="${1}_backend" target_image=$2 services env_entry current_env
    local enabled=${STAND_STUDIO_V1_WRITES_ENABLED:-false}

    services=$(docker service ls --filter "name=$service" --format '{{.Name}}') || return 1
    if [[ $'\n'$services$'\n' == *$'\n'"$service"$'\n'* ]]; then
        current_env=$(docker service inspect "$service" \
            --format '{{range .Spec.TaskTemplate.ContainerSpec.Env}}{{println .}}{{end}}') || return 1
        while IFS= read -r env_entry; do
            case "$env_entry" in
                STAND_STUDIO_V1_WRITES_ENABLED=*)
                    if stand_enabled "${env_entry#*=}" && ! stand_enabled "$enabled"; then
                        echo "Stand 031 is active on $service. Keep STAND_STUDIO_V1_WRITES_ENABLED=true in .env." >&2
                        return 1
                    fi
                    ;;
            esac
        done <<< "$current_env"
    fi

    if stand_enabled "$enabled"; then
        local contract
        contract=$(docker image inspect "$target_image" \
            --format '{{index .Config.Labels "xyz.singto1597.pixelstand.stand-writer-contract"}}') || return 1
        if [[ "$contract" != 031 ]]; then
            echo "Stand 031 requires a compatible backend image. Rejected $target_image." >&2
            return 1
        fi
    fi
}
