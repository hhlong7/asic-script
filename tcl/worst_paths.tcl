# List the worst setup and hold paths of a finished layout at one corner.
# Runs in OpenSTA; framework/paths.py sets the environment variables.
#
# Synthesis renames registers to _247_ and so on, but the net a register drives
# keeps its RTL name (datapath.y[1]). So each path end is reported by net name.

foreach lib $::env(STA_LIBS) { read_liberty $lib }
read_verilog $::env(STA_NETLIST)
link_design $::env(STA_TOP)
read_sdc $::env(STA_SDC)
read_spef $::env(STA_SPEF)

# The RTL name for one end of a path: the port, or the net the register drives.
# When a register drives an output pin through a buffer, the port name ends up on
# the far side of the buffer, so follow buffers until a real name appears.
proc end_name {pin} {
    set pin_name [get_property $pin full_name]
    if { [string first "/" $pin_name] < 0 } {
        return "port:$pin_name"
    }
    set cell [lindex [get_cells -of_objects $pin] 0]
    set first ""
    for {set hops 0} {$hops < 5 && $cell != ""} {incr hops} {
        set net [output_net $cell]
        if { $net == "" } { break }
        set name [get_property $net full_name]
        if { $first == "" } { set first $name }
        if { ![regexp {^(net\d+|_\d+_)$} $name] } { return $name }
        set cell [buffer_on $net]
    }
    return [expr { $first == "" ? $pin_name : $first }]
}

proc output_net {cell} {
    foreach pin [get_pins -of_objects $cell -filter "direction==output"] {
        set net [lindex [get_nets -quiet -of_objects $pin] 0]
        if { $net != "" } { return $net }
    }
    return ""
}

proc buffer_on {net} {
    foreach pin [get_pins -quiet -of_objects $net] {
        if { [get_property $pin direction] != "input" } { continue }
        set cell [lindex [get_cells -of_objects $pin] 0]
        if { [string match "*buf*" [get_property $cell ref_name]] } { return $cell }
    }
    return ""
}

set out [open $::env(STA_OUT) w]
puts $out "check\tslack\tstart\tend\tpins"

# The single worst setup path of each kind. The fmax estimate needs all four,
# because input and output delays grow with the clock period.
set inputs [all_inputs -no_clocks]
foreach {kind args} [list \
    in2out [list -from $inputs -to [all_outputs]] \
    in2reg [list -from $inputs -to [all_registers -data_pins]] \
    reg2out [list -from [all_registers -clock_pins] -to [all_outputs]] \
    reg2reg [list -from [all_registers -clock_pins] -to [all_registers -data_pins]]] {
    foreach path [find_timing_paths {*}$args -path_delay max] {
        puts $out "$kind\t[get_property $path slack]\t-\t-\t0"
    }
}

foreach {check delay} {setup max hold min} {
    set paths [find_timing_paths -path_delay $delay -sort_by_slack \
        -group_path_count $::env(STA_COUNT) -unique_paths_to_endpoint]
    foreach path $paths {
        set start [end_name [get_property $path startpoint]]
        set end [end_name [get_property $path endpoint]]
        set pins [llength [get_property $path points]]
        puts $out "$check\t[get_property $path slack]\t$start\t$end\t$pins"
    }
}
close $out
