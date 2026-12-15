"""用 JDK 直接验证项目的 SoundGate。仅时钟和安卓回调来源使用替身。"""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def main():
    source = Path(__file__).resolve().parents[1] / 'java/com/plinko/SoundGate.java'
    with TemporaryDirectory(prefix='danzhu_soundgate_') as d:
        root = Path(d)
        (root / 'SoundPool.java').write_text("""
package android.media;
public class SoundPool {
    public interface OnLoadCompleteListener {
        void onLoadComplete(SoundPool pool, int sid, int status);
    }
    private OnLoadCompleteListener listener;
    public void setOnLoadCompleteListener(OnLoadCompleteListener l) {listener=l;}
    public void complete(int sid, int status) {listener.onLoadComplete(this,sid,status);}
}
""", encoding='ascii')
        (root / 'SystemClock.java').write_text("""
package android.os;
public class SystemClock {
    private static long ticks;
    public static long elapsedRealtimeNanos() {return ++ticks*1000000L;}
}
""", encoding='ascii')
        (root / 'Check.java').write_text("""
import android.media.SoundPool;
import com.plinko.SoundGate;
public class Check {
    public static void main(String[] args) {
        SoundPool pool = new SoundPool();
        SoundGate gate = new SoundGate(pool);
        assert !gate.allReady();
        gate.expect(1);
        pool.complete(1,0);
        assert gate.allReady();
        double early = gate.readyMs();
        gate.expect(2);
        assert !gate.allReady() && gate.readyMs() < 0;
        pool.complete(3,0);
        gate.expect(3);
        assert !gate.allReady() && gate.readyCount()==2;
        pool.complete(2,0);
        assert gate.allReady() && gate.readyMs()>early;
        for (int i=4; i<=61; i++) gate.expect(i);
        for (int i=60; i>=4; i--) pool.complete(i,0);
        assert gate.readyCount()==60 && !gate.allReady() && gate.firstMissing()==61;
        pool.complete(61,1);
        assert gate.failedCount()==1 && !gate.allReady();
        pool.complete(61,0);
        assert gate.readyCount()==61 && gate.allReady();
        System.out.println("PASS SoundGate: late registration, callback order, failure, 61/61");
    }
}
""", encoding='ascii')
        subprocess.run(['javac', '-d', d, str(source), 'SoundPool.java', 'SystemClock.java',
                        'Check.java'], cwd=d, check=True)
        subprocess.run(['java', '-ea', '-cp', d, 'Check'], cwd=d, check=True)


if __name__ == '__main__':
    main()
