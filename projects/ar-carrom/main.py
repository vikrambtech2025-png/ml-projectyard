import argparse


def main():
    parser = argparse.ArgumentParser(
        description='AR Carrom - flick the striker with hand gestures')
    parser.add_argument('--width', type=int, default=960, help='working width')
    parser.add_argument('--height', type=int, default=720, help='working height')
    parser.add_argument('--cam', type=int, default=0, help='camera index')
    parser.add_argument('--ai', choices=['off', 'white', 'black'], default='off',
                        help='play against a built-in AI')
    parser.add_argument('--model', type=int, choices=[0, 1], default=0,
                        help='MediaPipe hand model complexity (0=faster, 1=more accurate)')
    args = parser.parse_args()

    ai = {'off': None, 'white': 'white', 'black': 'black'}[args.ai]

    from arcarom.game import GameApp
    GameApp(width=args.width, height=args.height, cam=args.cam,
            ai=ai, complexity=args.model).run()


if __name__ == '__main__':
    main()
