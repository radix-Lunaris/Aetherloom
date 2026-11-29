import sys

if __name__ == "__main__":
    if "--login-dialog" in sys.argv:
        from aetherloom.login_dialog import main
    else:
        from aetherloom.polished_native import main
    main()
