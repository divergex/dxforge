DIST := dist

# A source is a directory with its own Makefile providing `run` and `zip`; `zip` writes
# <directory name>.zip next to it. Add the directory here and `zip-<name>` / `run-<name>`
# exist (name = the directory's name).
SOURCES := feeds/synthetic feeds/yfinance-historical brokers/paper strategies/sma-cross metrics/strategy-dashboard

.PHONY: zip zip-sources clean

zip-sources: $(foreach dir,$(SOURCES),zip-$(notdir $(dir)))

clean:
	rm -rf $(DIST)
	$(foreach dir,$(SOURCES),$(MAKE) -C $(dir) clean;)

define source
.PHONY: zip-$(notdir $(1)) run-$(notdir $(1))

zip-$(notdir $(1)):
	$$(MAKE) -C $(1) zip
	mkdir -p $$(DIST)
	cp $(1)/$(notdir $(1)).zip $$(DIST)/

run-$(notdir $(1)):
	$$(MAKE) -C $(1) run
endef

$(foreach dir,$(SOURCES),$(eval $(call source,$(dir))))
