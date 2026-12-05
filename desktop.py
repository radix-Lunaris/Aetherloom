import sys

if __name__ == "__main__":
    if "--login-dialog" in sys.argv:
        from aetherloom.login_dialog import main
    elif "--native-ui" in sys.argv:
        from aetherloom.polished_native import main
    else:
        from aetherloom.web_desktop import main
    main()
