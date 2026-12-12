ROOT_DIR := $(realpath ../../..)
include $(ROOT_DIR)/config.mk

CONFIGS := $(if $(findstring -DVX_CFG_EXT_RTU_ENABLE,$(CONFIGS)),$(CONFIGS),$(CONFIGS) -DVX_CFG_EXT_RTU_ENABLE)
# CW-BVH4 scene -> build the RTU as a CW-BVH4 walker.
CONFIGS += -DVX_CFG_RTU_BVH_WIDTH=4

PROJECT := rt_raycast

SRC_DIR := $(VORTEX_HOME)/tests/raytracing/$(PROJECT)

SRCS := $(SRC_DIR)/main.cpp

VX_SRCS := $(SRC_DIR)/kernel.cpp
VX_HDRS := $(SRC_DIR)/common.h
HDRS := $(SRC_DIR)/common.h

# Reuse the regression/raycast OBJ assets (sphere.obj by default).
CXXFLAGS += -DASSETS_PATHS='"$(VORTEX_HOME)/tests/regression/raycast/assets"'

# Default to a small mesh + resolution so the CW-BVH4 fits the RTU
# per-lane pre-fetch budget and the simx run stays within the test cap.
OPTS ?= -m $(VORTEX_HOME)/tests/regression/raycast/assets/cube.obj -w 32 -h 24

KERNEL_LIB := vortex2

include ../common.mk

# Each traversal order uses the shared kernel source and separate compiler objects.
ifeq ($(notdir $(CURDIR)),$(PROJECT))
all: kernel-tile4.vxbin kernel-raster.vxbin
ifneq ($(filter --tile4,$(OPTS)),)
run-simx run-rtlsim run-xrt run-opae: kernel-tile4.vxbin
endif
ifneq ($(filter --static-raster,$(OPTS)),)
run-simx run-rtlsim run-xrt run-opae: kernel-raster.vxbin
endif

kernel-tile4.vxbin: order_flag := -DRT_RAYCAST_TILE4
kernel-raster.vxbin: order_flag := -DRT_RAYCAST_STATIC_RASTER
kernel-tile4.vxbin kernel-raster.vxbin: kernel-%.vxbin: $(VX_SRCS) $(VX_HDRS) $(VORTEX_KN_PATH)/lib$(KERNEL_LIB).a $(CONFIG_STAMP)
	@mkdir -p ../$(PROJECT)-$*
	$(MAKE) -C ../$(PROJECT)-$* -f ../$(PROJECT)/Makefile CONFIGS="$(CONFIGS) $(order_flag)" kernel.vxbin
	cp ../$(PROJECT)-$*/kernel.vxbin $@

.PHONY: clean-orders
clean: clean-orders
clean-orders:
	@for order in tile4 raster; do \
	  if test -d ../$(PROJECT)-$$order; then \
	    $(MAKE) -C ../$(PROJECT)-$$order -f ../$(PROJECT)/Makefile clean || exit 1; \
	  fi; \
	done
endif
