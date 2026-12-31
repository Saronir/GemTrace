CXX ?= c++
CPPFLAGS ?= -Iinclude
CXXFLAGS ?= -O3 -DNDEBUG -std=c++20 -Wall -Wextra -Wpedantic
LDFLAGS ?=
LDLIBS ?= -pthread
BUILD_DIR ?= build
WITH_HIP ?= 0
WITH_HIPRT ?= 0
HIPRT_ROOT ?= $(CURDIR)/build-hiprt/deps/HIPRT
HIPCC ?= hipcc
GPU_ARCH ?= gfx1201
HIPCXXFLAGS ?= -O3 -DNDEBUG -std=c++20 -Wall -Wextra
HIP_ARCH_FLAGS := $(foreach arch,$(GPU_ARCH),--offload-arch=$(arch))
CORE := fluorescence geometry diagram material spectrum illuminant polarization lighting birefringence renderer_crystal renderer backend image performance rocking maps literature paper_report optimizer
TEST_NAMES := physics geometry renderer polarization colorimetry materials lighting source_polarization birefringence pleochroism gpu_core gpu_transport backend performance maps optimizer fluorescence rocking sampling literature
ifeq ($(WITH_HIP),1)
EXTRA_OBJECTS := $(BUILD_DIR)/renderer_hip.o
LINKER := $(HIPCC)
LINK_FLAGS := $(HIPCXXFLAGS) $(HIP_ARCH_FLAGS)
ifeq ($(WITH_HIPRT),1)
HIPRT_LIBDIR := $(abspath $(HIPRT_ROOT))/dist/bin/Release
CPPFLAGS += -DGEMTRACE_HIPRT_BENCH
HIPCXXFLAGS += -isystem "$(abspath $(HIPRT_ROOT))"
LDLIBS += -L"$(HIPRT_LIBDIR)" -Wl,-rpath,"$(HIPRT_LIBDIR)" -lhiprt0300264 -lhiprtc
$(BUILD_DIR)/gemtrace: | $(HIPRT_LIBDIR)/libhiprt0300264.so
$(HIPRT_LIBDIR)/libhiprt0300264.so:
	@echo "Build the pinned HIP RT SDK first with bash tools/build_hiprt.sh"; exit 1
endif
else
CORE += hip_stub
LINKER := $(CXX)
LINK_FLAGS := $(CXXFLAGS)
endif
OBJECTS := $(addprefix $(BUILD_DIR)/,$(addsuffix .o,$(CORE))) $(EXTRA_OBJECTS)
TESTS := $(addprefix $(BUILD_DIR)/test_,$(TEST_NAMES))
TEST_OBJECTS := $(addsuffix .o,$(TESTS))
.PHONY: all test hip hiprt test-hip gpu-check clean
all: $(BUILD_DIR)/gemtrace
$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)
$(BUILD_DIR)/%.o: src/%.cpp | $(BUILD_DIR)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -MMD -MP -c $< -o $@
$(BUILD_DIR)/renderer_hip.o: src/renderer_hip.hip.cpp | $(BUILD_DIR)
	$(HIPCC) $(CPPFLAGS) $(HIPCXXFLAGS) $(HIP_ARCH_FLAGS) -MMD -MP -x hip -c $< -o $@
$(BUILD_DIR)/gemtrace: $(BUILD_DIR)/main.o $(OBJECTS)
	$(LINKER) $(LINK_FLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
# Keep host test compilation separate from linking. hipcc infers HIP language
# for a .cpp source and some SDKs then apply it to following object files too.
# Explicit targets also rebuild missing test objects when migrating existing
# binaries from older source-to-binary recipes; they are not intermediates.
$(TEST_OBJECTS) $(BUILD_DIR)/test_gpu_runtime.o: $(BUILD_DIR)/test_%.o: tests/test_%.cpp | $(BUILD_DIR)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -MMD -MP -c $< -o $@
$(TESTS) $(BUILD_DIR)/test_gpu_runtime: $(BUILD_DIR)/test_%: $(BUILD_DIR)/test_%.o $(OBJECTS) | $(BUILD_DIR)
	$(LINKER) $(LINK_FLAGS) $(LDFLAGS) $^ $(LDLIBS) -o $@
test: $(TESTS)
	./$(BUILD_DIR)/test_physics
	./$(BUILD_DIR)/test_geometry
	./$(BUILD_DIR)/test_renderer
	./$(BUILD_DIR)/test_polarization
	./$(BUILD_DIR)/test_colorimetry
	./$(BUILD_DIR)/test_materials
	./$(BUILD_DIR)/test_lighting
	./$(BUILD_DIR)/test_sampling
	./$(BUILD_DIR)/test_source_polarization
	./$(BUILD_DIR)/test_birefringence
	./$(BUILD_DIR)/test_pleochroism
	./$(BUILD_DIR)/test_gpu_core
	./$(BUILD_DIR)/test_gpu_transport
	./$(BUILD_DIR)/test_backend
	./$(BUILD_DIR)/test_performance
	./$(BUILD_DIR)/test_maps
	./$(BUILD_DIR)/test_rocking
	./$(BUILD_DIR)/test_literature
	./$(BUILD_DIR)/test_optimizer
	./$(BUILD_DIR)/test_fluorescence
hip:
	$(MAKE) WITH_HIP=1 BUILD_DIR=build-hip all
hiprt:
	$(MAKE) WITH_HIP=1 WITH_HIPRT=1 BUILD_DIR=build-hiprt GPU_ARCH=gfx1201 all
test-hip:
	$(MAKE) WITH_HIP=1 BUILD_DIR=build-hip test
gpu-check:
	$(MAKE) WITH_HIP=1 BUILD_DIR=build-hip build-hip/test_gpu_runtime
	./build-hip/test_gpu_runtime --require-device
clean:
	rm -rf build build-hip
-include $(wildcard $(BUILD_DIR)/*.d)
