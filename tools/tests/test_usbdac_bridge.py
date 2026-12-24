"""Run the USB DAC bridge on the host, with stand-ins for the USB receiver and AAudio."""
import os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PACKET=256
SECOND=48000//PACKET+1
DISCONNECTED,NO_SERVICE,INVALID_STATE=-899,-881,-895
ATTEMPTS=10

class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory=tempfile.TemporaryDirectory(prefix='n3-usbdac-');cls.addClassCleanup(directory.cleanup)
        cls.bridge=Path(directory.name)/'bridge';receiver=Path(directory.name)/'bridge.o'
        flags=['-O2','-Wall','-Wextra','-Werror']
        renames=['-Dopen=usb_open','-Dclose=usb_close','-Dioctl=usb_ioctl','-Dread=usb_read','-Dusleep=host_usleep','-Dclock_gettime=host_clock']
        subprocess.run(['clang',*flags,'-fno-builtin','-DHOST_TEST',*renames,'-c',str(ROOT/'tools/n3-usbdac-bridge.c'),'-o',str(receiver)],check=True)
        subprocess.run(['clang',*flags,str(receiver),str(ROOT/'tools/tests/usbdac_stand_in.c'),'-o',str(cls.bridge)],check=True)

    def play(self,*failures,packets=SECOND,limit=0):
        """Send packets to the bridge as its service does; failures are (call, first, last, error)."""
        fail=' '.join('%s:%d:%d:%d'%failure for failure in failures)
        result=subprocess.run([str(self.bridge),'service',str(limit)],env=dict(os.environ,STAND_IN_PACKETS=str(packets),STAND_IN_FAIL=fail),capture_output=True,text=True,timeout=60)
        events=[line.split() for line in result.stderr.splitlines()]
        self.log=result.stdout
        self.status=[value for name,value in events if name=='status']
        self.opened=[value for name,value in events if name=='open'];self.closed=[value for name,value in events if name=='close']
        self.frames=max([int(value) for name,value in events if name=='frames'],default=0)
        self.seconds=max(int(value) for name,value in events if name=='time')/1000
        self.assertIn(result.returncode,(0,1),result.stdout+result.stderr)
        self.assertEqual(self.opened,self.closed,'Every stream must be closed, in order')
        return result.returncode

    def assert_played_everything(self,code,packets=SECOND):
        self.assertEqual(code,0,self.log);self.assertEqual(self.frames,packets*PACKET)
        self.assertEqual((self.status[0],set(self.status[1:-1]),self.status[-1]),('waiting',{'playing'},'off'))

    # Bugs caught: 0, False positives: 0
    def test_plays_all_audio_on_one_stream(self):
        self.assert_played_everything(self.play());self.assertEqual(len(self.opened),1);self.assertNotIn('AAUDIO_REOPEN',self.log)

    # Bugs caught: 0, False positives: 0
    def test_an_output_change_continues_on_a_new_stream(self):
        # Call 50 starts a packet, call 51 writes the rest of it.
        for call in [50,51]:
            with self.subTest(call=call):
                self.assert_played_everything(self.play(('write',call,call,DISCONNECTED)))
                self.assertEqual(len(self.opened),2);self.assertEqual(self.log.count('AAUDIO_REOPEN'),1)

    # Bugs caught: 0, False positives: 0
    def test_an_output_that_needs_a_moment_is_retried(self):
        change=('write',50,50,DISCONNECTED)
        for name,failure in {'open':('open',2,4,NO_SERVICE),'prefill':('prefill',2,4,DISCONNECTED),'start':('start',2,4,INVALID_STATE)}.items():
            with self.subTest(failing=name):self.assert_played_everything(self.play(change,failure))

    # Bugs caught: 0, False positives: 0
    def test_a_long_session_survives_any_number_of_output_changes(self):
        # 30 changes, each after more than two seconds of sound.
        changes=[('write',n*1000,n*1000,DISCONNECTED) for n in range(1,31)];packets=90*SECOND
        self.assert_played_everything(self.play(*changes,packets=packets),packets)
        self.assertEqual(self.log.count('AAUDIO_REOPEN'),30)

    # Bugs caught: 0, False positives: 0
    def test_an_output_that_stays_away_ends_with_the_error_status(self):
        lost=('write',50,50,DISCONNECTED);forever=10**6
        for name,failures in {'cannot open':[lost,('open',2,forever,NO_SERVICE)],'cannot start':[lost,('start',2,forever,NO_SERVICE)],'opens but never plays':[('write',50,forever,DISCONNECTED)]}.items():
            with self.subTest(name):
                self.assertEqual(self.play(*failures,packets=60*SECOND),1);self.assertEqual(self.status[-1],'error')
                self.assertEqual(self.log.count('AAUDIO_REOPEN'),ATTEMPTS)
                # The first attempt is immediate, the others wait for Android.
                self.assertAlmostEqual(self.seconds,.2*(ATTEMPTS-1),delta=.2)

    # Bugs caught: 0, False positives: 0
    def test_other_failures_end_with_the_error_status_at_once(self):
        for failure in [('open',1,1,NO_SERVICE),('prefill',1,1,INVALID_STATE),('start',1,1,INVALID_STATE),('write',50,50,INVALID_STATE)]:
            with self.subTest(failure=failure):
                self.assertEqual(self.play(failure),1);self.assertEqual(self.status[-1],'error');self.assertNotIn('AAUDIO_REOPEN',self.log)

    # Bugs caught: 0, False positives: 0
    def test_a_new_stream_that_takes_no_audio_uses_up_the_attempts(self):
        # Every stream after the first stalls for three seconds and then disconnects.
        failures=[('write',50,50,DISCONNECTED)]
        for n in range(20):first=51+n*31;failures+=[('write',first,first+29,1),('write',first+30,first+30,DISCONNECTED)]
        self.assertEqual(self.play(*failures),1);self.assertEqual(self.status[-1],'error');self.assertEqual(self.log.count('AAUDIO_REOPEN'),ATTEMPTS)

    # Bugs caught: 0, False positives: 0
    def test_another_failure_right_after_a_reopen_ends_with_the_error_status(self):
        self.assertEqual(self.play(('write',50,50,DISCONNECTED),('write',52,52,INVALID_STATE)),1)
        self.assertEqual(self.status[-1],'error');self.assertEqual(self.log.count('AAUDIO_REOPEN'),1)

    # Bugs caught: 0, False positives: 0
    def test_a_pause_on_the_computer_gives_the_next_stream_all_attempts(self):
        almost=[('write',50,50,DISCONNECTED),('open',2,ATTEMPTS,NO_SERVICE)]
        self.assertEqual(self.play(*almost,('usb',60,900,1),('write',140,140,DISCONNECTED)),0,self.log)
        self.assertEqual(self.frames,SECOND*PACKET);self.assertEqual(self.status[-1],'off')

    # Bugs caught: 0, False positives: 0
    def test_a_timed_run_ends_on_time_while_reopening(self):
        self.assertEqual(self.play(('write',50,50,DISCONNECTED),('open',2,10**6,NO_SERVICE),packets=60*SECOND,limit=1),0,self.log)
        self.assertLess(self.seconds,1.3)

if __name__=='__main__':unittest.main()
