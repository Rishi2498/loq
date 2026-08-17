# # from services.test_analyzer import TestAnalyzer
# # from models.test_failure import TestFailure

# # failure = TestFailure(
# #     framework="pytest",
# #     file="tests/test_login.py",
# #     test_name="test_login",
# #     error_type="AssertionError",
# #     message="Expected True but got False",
# # )

# # analyzer = TestAnalyzer()

# # report = analyzer.analyze(
# #     [failure],
# #     workspace="."
# # )

# # print(report[0].to_dict())
# from services.project_analyzer import ProjectAnalyzer

# ctx = ProjectAnalyzer.analyze(
#     "your_project_path"
# )

# print(ctx.manage_py)

# print(ctx.package_json)

# print(ctx.dockerfile)

# print(ctx.docker_compose)

# print(ctx.readme)

# print(ctx.env_file)

# print(ctx.apps)