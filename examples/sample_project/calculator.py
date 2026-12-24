"""一个故意留有 bug 的小模块，供 GlassAgent 演示「读代码 → 改代码 → 跑测试」。"""


def add(a, b):
    """返回两数之和。"""
    return a + b


def average(numbers):
    """返回列表平均值；空列表时会触发 ZeroDivisionError（待修复）。"""
    return sum(numbers) / len(numbers)
