from auth import require_login


def main() -> None:
    require_login()
    from ui.dashboard import render

    render()


main()
