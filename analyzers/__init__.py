"""
分析器模块初始化
"""

# 只导入静态分析器，避免触发动态分析器的依赖
from .static import (
    PatternMatcher,
    DataFlowAnalyzer,
    ControlFlowAnalyzer,
    TaintAnalyzer,
    DependencyChecker
)

__all__ = [
    # 静态分析器
    'PatternMatcher',
    'DataFlowAnalyzer',
    'ControlFlowAnalyzer',
    'TaintAnalyzer',
    'DependencyChecker'
]

# 动态分析器的导入移到需要时再执行
# from .dynamic import (
#     SyscallMonitor,
#     NetworkMonitor,
#     FileMonitor
# )
# 
# __all__.extend([
#     # 动态分析器
#     'SyscallMonitor',
#     'NetworkMonitor',
#     'FileMonitor'
# ])
