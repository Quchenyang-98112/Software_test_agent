# -*- coding: utf-8 -*-
"""
猜数字小游戏 — Python 示例源码
用于 AI 测试 Agent 的源码分析 + 动态测试演示

功能：
- 随机生成一个 1~100 的目标数字
- 玩家输入猜测，程序给出提示（太大/太小/正确）
- 记录猜测次数，限制最大尝试次数
- 支持重新开始
"""

import random
import sys


class NumberGuessingGame:
    """猜数字游戏核心类"""

    MIN_NUMBER = 1
    MAX_NUMBER = 100
    MAX_ATTEMPTS = 7

    def __init__(self):
        self.target = random.randint(self.MIN_NUMBER, self.MAX_NUMBER)
        self.attempts = 0
        self.guess_history = []
        self.game_over = False
        self.won = False

    def make_guess(self, guess: int) -> dict:
        """
        玩家进行一次猜测

        Args:
            guess: 玩家猜测的数字

        Returns:
            dict: 包含结果信息的字典
                - status: 'too_high' | 'too_low' | 'correct' | 'invalid' | 'game_over'
                - message: 提示信息
                - attempts: 当前已尝试次数
                - remaining: 剩余可尝试次数
        """
        if self.game_over:
            return {
                "status": "game_over",
                "message": "游戏已结束，请重新开始。",
                "attempts": self.attempts,
                "remaining": 0,
            }

        if not isinstance(guess, int) or guess < self.MIN_NUMBER or guess > self.MAX_NUMBER:
            return {
                "status": "invalid",
                "message": f"请输入 {self.MIN_NUMBER}~{self.MAX_NUMBER} 之间的整数。",
                "attempts": self.attempts,
                "remaining": self.MAX_ATTEMPTS - self.attempts,
            }

        self.attempts += 1
        self.guess_history.append(guess)
        remaining = self.MAX_ATTEMPTS - self.attempts

        if guess == self.target:
            self.game_over = True
            self.won = True
            return {
                "status": "correct",
                "message": f"🎉 恭喜！答案就是 {self.target}，你用了 {self.attempts} 次猜中！",
                "attempts": self.attempts,
                "remaining": remaining,
            }

        if self.attempts >= self.MAX_ATTEMPTS:
            self.game_over = True
            return {
                "status": "game_over",
                "message": f"💔 次数用尽！正确答案是 {self.target}。",
                "attempts": self.attempts,
                "remaining": 0,
            }

        if guess > self.target:
            return {
                "status": "too_high",
                "message": f"📉 太大了！还有 {remaining} 次机会。",
                "attempts": self.attempts,
                "remaining": remaining,
            }
        else:
            return {
                "status": "too_low",
                "message": f"📈 太小了！还有 {remaining} 次机会。",
                "attempts": self.attempts,
                "remaining": remaining,
            }

    def restart(self) -> None:
        """重新开始游戏"""
        self.target = random.randint(self.MIN_NUMBER, self.MAX_NUMBER)
        self.attempts = 0
        self.guess_history = []
        self.game_over = False
        self.won = False

    def get_hint(self) -> str:
        """获取当前提示（基于历史猜测缩小范围）"""
        if not self.guess_history:
            return f"提示：数字在 {self.MIN_NUMBER}~{self.MAX_NUMBER} 之间"

        lower = self.MIN_NUMBER
        upper = self.MAX_NUMBER
        for g in self.guess_history:
            if g > self.target and g < upper:
                upper = g
            elif g < self.target and g > lower:
                lower = g
        return f"提示：数字在 {lower}~{upper} 之间"

    def get_stats(self) -> dict:
        """获取游戏统计信息"""
        return {
            "target": self.target if self.game_over else "?",
            "attempts": self.attempts,
            "max_attempts": self.MAX_ATTEMPTS,
            "history": self.guess_history,
            "game_over": self.game_over,
            "won": self.won,
        }


def play_cli():
    """命令行交互入口"""
    print("=" * 40)
    print("🎮  猜数字小游戏")
    print("=" * 40)
    print(f"规则：我想了一个 {NumberGuessingGame.MIN_NUMBER}~{NumberGuessingGame.MAX_NUMBER} 之间的数字，")
    print(f"      你有 {NumberGuessingGame.MAX_ATTEMPTS} 次机会猜中它。\n")

    game = NumberGuessingGame()

    while not game.game_over:
        try:
            guess_input = input("请输入你的猜测：")
            guess = int(guess_input.strip())
        except ValueError:
            print("⚠️  请输入有效的整数！")
            continue
        except KeyboardInterrupt:
            print("\n👋 再见！")
            sys.exit(0)

        result = game.make_guess(guess)
        print(result["message"])

        if result["status"] in ("too_high", "too_low"):
            print(game.get_hint())

    # 游戏结束
    stats = game.get_stats()
    if stats["won"]:
        print(f"\n🏆 最终统计：{stats['attempts']}/{stats['max_attempts']} 次猜中")
    else:
        print(f"\n📊 你的猜测历史：{stats['history']}")

    # 询问是否再来一局
    again = input("\n再来一局？(y/n): ").strip().lower()
    if again in ("y", "yes", "是"):
        play_cli()
    else:
        print("👋 感谢游玩，再见！")


# API 风格接口（用于 HTTP 测试）
def api_new_game() -> dict:
    """创建新游戏（API 接口）"""
    return {"game_id": f"game_{random.randint(100000, 999999)}", "message": "新游戏已创建"}


def api_guess(game_id: str, guess: int) -> dict:
    """提交猜测（API 接口）"""
    # 模拟游戏逻辑
    game = NumberGuessingGame()
    result = game.make_guess(guess)
    return {
        "game_id": game_id,
        "guess": guess,
        **result,
    }


def api_get_stats(game_id: str) -> dict:
    """获取游戏统计（API 接口）"""
    game = NumberGuessingGame()
    return {
        "game_id": game_id,
        **game.get_stats(),
    }


if __name__ == "__main__":
    play_cli()
