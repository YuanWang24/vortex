ROOT_DIR := $(realpath ../../..)
include $(ROOT_DIR)/config.mk

RTL := $(VORTEX_HOME)/hw/rtl
TB := $(VORTEX_HOME)/hw/unittest/rtu_core
VERILATOR ?= $(VERILATOR_PATH)/bin/verilator
JOBS ?= 4
VERILATOR_OPTS ?=
TTP_FLAGS ?= -DVX_CFG_RTU_TTP_ENABLE -DVX_CFG_RTU_TTP_THRESHOLD=2
INCLUDES := -I$(ROOT_DIR)/hw -I$(RTL) -I$(RTL)/libs -I$(RTL)/interfaces -I$(RTL)/fpu \
            -I$(RTL)/rtu -I$(RTL)/mem -I$(RTL)/core -I$(RTL)/cache -I$(VORTEX_HOME)/hw/dpi
PKGS := $(RTL)/VX_gpu_pkg.sv $(RTL)/fpu/VX_fpu_pkg.sv $(RTL)/rtu/VX_rtu_pkg.sv

.PHONY: check-ttp check-control check-core
check-ttp: check-control check-core

check-control:
	$(VERILATOR) --binary --timing --top-module ttp_tb --Mdir control_obj -j $(JOBS) \
	    $(RTL)/rtu/VX_rtu_prefetch_walk.sv $(RTL)/rtu/VX_rtu_prefetch_issue.sv $(TB)/ttp_tb.sv
	./control_obj/Vttp_tb

check-core:
	$(VERILATOR) --binary --timing $(VERILATOR_OPTS) -Wno-fatal --top-module ttp_core_tb --Mdir core_obj \
	    --output-split 3000 -j $(JOBS) -DVX_CFG_XLEN=$(XLEN) -DVX_CFG_EXT_RTU_ENABLE \
	    $(TTP_FLAGS) $(INCLUDES) $(PKGS) $(TB)/ttp_core_tb.sv
	./core_obj/Vttp_core_tb
