import argparse

import chess


def main():
    parser = argparse.ArgumentParser(description='AR Chess - move pieces with hand gestures')
    parser.add_argument('--width', type=int, default=960, help='working width')
    parser.add_argument('--height', type=int, default=720, help='working height')
    parser.add_argument('--cam', type=int, default=0, help='camera index')
    parser.add_argument('--ai', choices=['off', 'white', 'black'], default='off',
                        help='play against a built-in AI')
    parser.add_argument('--model', type=int, choices=[0, 1], default=0,
                        help='MediaPipe hand model complexity (0=faster, 1=more accurate)')
    parser.add_argument('--view', choices=['top', 'table'], default='top',
                        help='board camera angle: top-down (default) or low tabletop')
    args = parser.parse_args()

    ai = {'off': None, 'white': chess.WHITE, 'black': chess.BLACK}[args.ai]

    from archess.game import GameApp
    GameApp(width=args.width, height=args.height, cam=args.cam,
            ai=ai, complexity=args.model, view=args.view).run()


if __name__ == '__main__':
    main()
