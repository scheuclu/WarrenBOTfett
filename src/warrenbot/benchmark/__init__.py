"""S&P 500 Total Return shadow portfolio, TWR unitization, and performance analytics."""

from warrenbot.benchmark.sp500 import (
    BenchmarkMarketQuotes,
    PerformanceAnalytics,
    ShadowSP500Engine,
    compute_performance_analytics,
    fetch_benchmark_quotes,
)

__all__ = [
    "BenchmarkMarketQuotes",
    "PerformanceAnalytics",
    "ShadowSP500Engine",
    "compute_performance_analytics",
    "fetch_benchmark_quotes",
]
