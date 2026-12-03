cmake_minimum_required(VERSION 3.20)
project(sovereign_orchestration_native LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(Threads REQUIRED)

add_library(sovereign_agent_pool STATIC
    agent_pool.cpp
    agent_pool.hpp
)
target_include_directories(sovereign_agent_pool PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(sovereign_agent_pool PUBLIC Threads::Threads)

if(MSVC)
    target_compile_options(sovereign_agent_pool PRIVATE /W4)
else()
    target_compile_options(sovereign_agent_pool PRIVATE -Wall -Wextra -Wpedantic)
endif()

enable_testing()
add_executable(agent_pool_test test_agent_pool.cpp)
target_link_libraries(agent_pool_test PRIVATE sovereign_agent_pool)
add_test(NAME AgentThreadPoolTest COMMAND agent_pool_test)
