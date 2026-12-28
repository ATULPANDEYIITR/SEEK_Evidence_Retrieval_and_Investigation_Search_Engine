#include <filesystem>
#include <iostream>
#include <string>

namespace {
constexpr const char* kVersion = "2.0.0";

int self_test() {
    const std::string project = "SEEK Evidence Retrieval and Investigation Search Engine";
    if (project.empty() || std::string(kVersion).empty()) {
        std::cerr << "diagnostics self-test failed\n";
        return 1;
    }
    std::cout << "diagnostics self-test passed; version=" << kVersion << '\n';
    return 0;
}

int check_data_dir(const std::string& value) {
    const std::filesystem::path directory(value);
    std::error_code error;
    if (!std::filesystem::exists(directory, error) || error || !std::filesystem::is_directory(directory, error)) {
        std::cerr << "data directory does not exist or is not a directory\n";
        return 2;
    }
    std::cout << "data directory is accessible: " << directory.lexically_normal().string() << '\n';
    return 0;
}
}  // namespace

int main(int argc, char* argv[]) {
    if (argc == 2 && std::string(argv[1]) == "--version") {
        std::cout << "SEEK diagnostics " << kVersion << '\n';
        return 0;
    }
    if (argc == 2 && std::string(argv[1]) == "--self-test") {
        return self_test();
    }
    if (argc == 3 && std::string(argv[1]) == "--check-data-dir") {
        return check_data_dir(argv[2]);
    }
    std::cout << "SEEK diagnostics " << kVersion << "\n"
              << "Usage: seek-diagnostics --version | --self-test | --check-data-dir PATH\n";
    return argc == 1 ? 0 : 64;
}
