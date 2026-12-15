local mp = require 'mp'
local opts = {quit_after = 0}
require('mp.options').read_options(opts, 'progress')
local last = 0
mp.observe_property('time-pos', 'number', function(_, t)
    if t then last = math.max(0, math.floor(t)) end
end)
if opts.quit_after > 0 then
    mp.add_timeout(opts.quit_after, function() mp.commandv('quit') end)
end
mp.register_event('end-file', function(event)
    local f = assert(io.open(os.getenv('SER_RESULT'), 'w'))
    f:write(last, ' ', event.reason or 'error')
    f:close()
end)
